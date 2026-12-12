"""Customer-facing previews, enquiries and publication of authorised work."""

import re
import uuid

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import security, views
from .models import CustomerReview, GuestContact, Order, Product, ProjectStory, User
from .workflow import (
    checkout,
    clean_image,
    configure,
    event,
    number,
    require,
    roles,
    split,
    text,
)


class GuestForm(forms.Form):
    name = forms.CharField(max_length=90, label="Your name")
    phone = forms.RegexField(
        regex=r"^\+?[0-9 ()-]{7,24}$",
        label="Phone or WhatsApp",
        widget=forms.TextInput(attrs={"type": "tel"}),
    )
    email = forms.EmailField(required=False, label="Email (optional)")
    company = forms.CharField(max_length=120, label="Company or team")
    address = forms.CharField(max_length=600, label="Delivery town and postcode")
    deadline = forms.DateField(
        label="Requested delivery date", widget=forms.DateInput(attrs={"type": "date"})
    )
    brief = forms.CharField(
        required=False,
        max_length=2000,
        label="Notes for Sales",
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    logo = forms.FileField(
        required=False,
        label="Logo (optional)",
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg"}),
    )
    consent = forms.BooleanField(label="Sales may contact me about this request.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["deadline"].widget.attrs["min"] = timezone.localdate().isoformat()

    def clean_phone(self):
        phone = self.cleaned_data["phone"]
        if not 7 <= len(re.sub(r"\D", "", phone)) <= 15:
            raise forms.ValidationError("Enter a valid phone number.")
        return phone

    def clean_deadline(self):
        due = self.cleaned_data["deadline"]
        if due < timezone.localdate():
            raise forms.ValidationError("Choose today or a future date.")
        return due


@require_POST
def guest(req, code):
    b = views.brand_for(req, code)
    if req.user.is_authenticated:
        raise PermissionDenied
    if security.limited(req) or req.POST.get("website"):
        return HttpResponse(
            "Please wait before submitting another request.", status=429
        )
    token = req.session.get("submit_" + code)
    items = req.session.get("cart_" + code, [])
    if not token or req.POST.get("submission") != token or not items:
        return redirect(f"/list/{code}/")
    form = GuestForm(req.POST, req.FILES)
    if form.is_valid():
        data = form.cleaned_data
        try:
            with transaction.atomic():
                # Isolated, non-login identity for the existing order FK. Never
                # associate a guest with a real account by unverified email.
                actor = User.objects.create_user(
                    "guest-" + uuid.uuid4().hex, is_active=False
                )
                o = checkout(
                    actor,
                    b,
                    items,
                    {
                        "company": data["company"],
                        "address": data["address"],
                        "deadline": data["deadline"].isoformat(),
                        "brief": data["brief"],
                        "mode": "quote",
                    },
                    req.FILES,
                )
                o.submission = token
                o.source = "Guest website"
                from .marketing import apply_referral

                apply_referral(req, o)
                o.save(update_fields=["submission", "source", "referral"])
                GuestContact.objects.create(
                    order=o, name=data["name"], phone=data["phone"], email=data["email"]
                )
        except IntegrityError:
            form.add_error(None, "Request already submitted. Check your reference.")
        except ValueError as exc:
            form.add_error(None, str(exc))
        else:
            for prefix in ("cart_", "submit_", "brief_", "brief_date_"):
                req.session.pop(prefix + code, None)
            req.session["receipt_" + code] = str(o.pk)
            return redirect(f"/received/{code}/")
    return render(
        req,
        "cart.html",
        dict(
            b=b,
            items=items,
            guest_form=form,
            token=token,
            saved_brief=req.session.get("brief_" + code, ""),
            estimate=sum(i["qty"] * i["estimate"] for i in items),
        ),
        status=400,
    )


def receipt(req, code):
    b = views.brand_for(req, code)
    order = get_object_or_404(
        Order, pk=req.session.get("receipt_" + code), brand=b, guest__isnull=False
    )
    response = render(
        req, "received.html", dict(b=b, reference=order.ref, status=order.status)
    )
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
@require_POST
@transaction.atomic
def link_buyer(req, pk):
    order = get_object_or_404(Order.objects.select_for_update(), pk=pk)
    if "sales" not in roles(req.user, order.brand_id):
        raise PermissionDenied
    contact = get_object_or_404(GuestContact, order=order)
    if (
        not contact.email
        or order.buyer.is_active
        or order.accepted
        or order.cancelled
        or order.closed
    ):
        raise PermissionDenied
    # Never expose account existence publicly. Staff first confirm the contact offline.
    candidates = User.objects.filter(
        is_active=True,
        is_staff=False,
        is_superuser=False,
        username__iexact=contact.email,
        email__iexact=contact.email,
        grant__isnull=True,
    )
    if req.POST.get("confirmed") != "yes" or candidates.count() != 1:
        messages.error(
            req,
            "Confirm the contact and check that the buyer has a verified account with the same email.",
        )
    else:
        order.buyer = candidates.get()
        order.version += 1
        order.save(update_fields=["buyer", "version"])
        event(order, req.user, "sales", "Guest enquiry linked to verified buyer")
    return redirect(f"/order/{pk}/?role=sales")


def kit(req):
    b = views.brand_for(req, "mg")
    ribbons = ("No ribbon", "Champagne", "Emerald", "Burgundy")
    sleeve_styles = {
        "standard": "Standard",
        "chinese-new-year": "Chinese New Year gifts",
        "hari-raya": "Hari Raya gifts",
        "christmas": "Christmas gift sets",
        "events": "Event giveaways",
    }
    sleeve = (req.POST if req.method == "POST" else req.GET).get("sleeve", "standard")
    if sleeve not in sleeve_styles:
        sleeve = "standard"
    choices = [
        p
        for p in Product.objects.filter(
            brand=b, active=True, sizes="", components=""
        ).order_by("pk")
        if p.colours and p.finishes
    ]
    options = [(p, split(p.colours), split(p.finishes)) for p in choices]
    if req.method == "POST":
        try:
            n = number(req.POST.get("qty"), 1, 100000)
            budget = number(req.POST.get("budget"), 1, 999999)
            selected = req.POST.getlist("product")
            require(
                1 <= len(selected) <= 6 and len(set(selected)) == len(selected),
                "Choose one to six distinct products.",
            )
            items = []
            for p in choices:
                if str(p.pk) in selected:
                    items.append(
                        configure(
                            p,
                            dict(
                                qty=n,
                                colour=req.POST.get(f"colour_{p.pk}"),
                                finish=req.POST.get(f"finish_{p.pk}"),
                            ),
                        )
                    )
            require(len(items) == len(selected), "Refresh the available products.")
            require(
                sum(i["estimate"] for i in items) <= budget * 100,
                "Your selection exceeds your budget per gift.",
            )
            cart = req.session.get("cart_mg", [])
            require(len(items) + len(cart) <= 30, "Quote list is full.")
            note = text(req.POST, "message", 240, True)
            brief = req.session.get("brief_mg", "")
            brief += f"\n{n} gift sets · budget RM {budget} each · " + ", ".join(
                i["name"] for i in items
            )
            brief += ". Quote box and packing separately. " + note
            if sleeve != "standard":
                brief += " · Requested sleeve · " + sleeve_styles[sleeve]
            ribbon = req.POST.get("ribbon", ribbons[0])
            require(ribbon in ribbons, "Choose an available ribbon.")
            if ribbon != ribbons[0]:
                brief += " · Ribbon · " + ribbon
            require(len(brief) <= 2000, "Shorten your saved brief first.")
            req.session["brief_mg"] = brief.strip()
            req.session["cart_mg"] = cart + items
            return redirect("/list/mg/")
        except ValueError as exc:
            messages.error(req, str(exc))
    return render(
        req,
        "kit.html",
        dict(
            b=b,
            options=options,
            sleeve=sleeve,
            sleeve_styles=sleeve_styles,
            ribbons=ribbons,
        ),
    )


def published(code):
    return dict(
        stories=ProjectStory.objects.filter(
            order__brand_id=code,
            order__closed=True,
            order__cancelled=False,
            published=True,
        ).order_by("-updated"),
        reviews=CustomerReview.objects.filter(
            order__brand_id=code,
            order__closed=True,
            order__cancelled=False,
            published=True,
        ).order_by("-created"),
    )


def portfolio(req, code):
    b = views.brand_for(req, code)
    ctx = published(code)
    industries = sorted(set(ctx["stories"].values_list("industry", flat=True)))
    industry = req.GET.get("industry", "")
    if industry in industries:
        ctx["stories"] = ctx["stories"].filter(industry=industry)
    return render(
        req,
        "portfolio.html",
        dict(b=b, industries=industries, industry=industry, **ctx),
    )


def story_photo(req, pk):
    story = get_object_or_404(
        ProjectStory.objects.filter(
            published=True, order__closed=True, order__cancelled=False
        ),
        pk=pk,
    )
    response = FileResponse(story.picture.open(), content_type="image/png")
    response["Cache-Control"] = "no-store"
    return response


@login_required
@require_POST
@transaction.atomic
def review(req, pk):
    o = get_object_or_404(
        Order.objects.select_for_update().exclude(source="Demo training"),
        pk=pk,
        buyer=req.user,
        closed=True,
        cancelled=False,
    )
    if req.POST.get("withdraw"):
        CustomerReview.objects.filter(order=o).delete()
    else:
        try:
            require(
                req.POST.get("consent") == "yes" and o.lines.exists() and o.delivered,
                "Confirm publication after delivery.",
            )
            CustomerReview.objects.update_or_create(
                order=o,
                defaults={
                    "rating": number(req.POST.get("rating"), 1, 5),
                    "body": text(req.POST, "review", 450),
                    "published": False,
                },
            )
            messages.success(req, "Thank you. Your review is awaiting moderation.")
        except ValueError as exc:
            messages.error(req, str(exc))
    return redirect(f"/order/{pk}/?role=buyer")


@login_required
def editorial(req, code):
    b = views.brand_for(req, code)
    if "catalog" not in roles(req.user, b):
        raise PermissionDenied
    completed = Order.objects.filter(brand=b, closed=True, cancelled=False).exclude(
        source="Demo training"
    )
    if req.method == "POST":
        with transaction.atomic():
            o = get_object_or_404(
                completed.select_for_update(), pk=req.POST.get("order")
            )
            action = req.POST.get("action")
            try:
                if action == "publish":
                    require(
                        o.lines.exists()
                        and o.delivered
                        and req.POST.get("consent") == "yes",
                        "Verify delivery and obtain permission first.",
                    )
                    ProjectStory.objects.update_or_create(
                        order=o,
                        defaults=dict(
                            headline=text(req.POST, "headline", 100),
                            industry=text(req.POST, "industry", 60),
                            summary=text(req.POST, "summary", 480),
                            picture=clean_image(req.FILES.get("picture")),
                            approved_by=req.user,
                            published=True,
                        ),
                    )
                elif action == "hide":
                    ProjectStory.objects.filter(order=o).update(published=False)
                elif action in ["approve", "remove"]:
                    entry = get_object_or_404(
                        CustomerReview, order=o, pk=req.POST.get("review")
                    )
                    require(
                        entry.body.splitlines()
                        == req.POST.get("original", "").splitlines()
                        and str(entry.rating) == req.POST.get("rating"),
                        "Review changed. Refresh first.",
                    )
                    entry.published = action == "approve"
                    entry.save(update_fields=["published"])
                else:
                    return HttpResponseBadRequest()
                event(o, req.user, "catalog", "Portfolio · " + action)
                messages.success(req, "Publication settings updated.")
            except ValueError as exc:
                messages.error(req, str(exc))
        return redirect(req.path)
    return render(
        req,
        "editorial.html",
        dict(
            **views.navigation(req, b, "catalog"),
            completed=completed.select_related("story", "review").order_by("-created"),
        ),
    )
