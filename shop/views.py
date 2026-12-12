import csv, uuid
from datetime import timedelta
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.views import PasswordResetView
from django.core import signing
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import Q
from django.core.paginator import Paginator
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render, redirect
from django.views.decorators.http import require_POST, require_safe
from .workflow import *
from . import dashboard, live
from .forms import ProductForm, ProjectBriefForm
from .documents import pdf
from .catalogue import CATALOGUE_SORTS, quantity_or_none
from .studio_content import (
    BRIEF_FINISHES,
    BRIEF_ITEMS,
    CY_BRANCHES,
    CY_RANGES,
    CY_TECHNIQUES,
    DEPARTMENT_GUIDANCE,
)


def context(request):
    code = getattr(request, "brand_code", request.session.get("brand", "cy"))
    staff = request.user.is_authenticated and (
        request.user.is_superuser or Grant.objects.filter(user=request.user).exists()
    )
    from .marketing import public_context
    return dict(
        **public_context(request, code, staff),
        code=code,
        brands=BRANDS,
        brand_name=dict(BRANDS).get(code),
        staff=staff,
        cart_count=len(request.session.get("cart_" + code, [])),
        saved_count=len(request.session.get("saved_" + code, [])),
        local=settings.DEBUG,
        email_enabled=settings.EMAIL_DELIVERY_ENABLED,
        today=timezone.localdate().isoformat(),
    )


def brand_for(req, code):
    b = get_object_or_404(Brand, pk=code)
    req.brand_code = code
    req.store_chat = b.whatsapp
    req.session["brand"] = code
    return b


def sent(req):
    return render(
        req,
        "account.html",
        dict(
            title="Check your email",
            info="If eligible, you will receive a link. In local development the link is printed in the server console.",
        ),
    )


def email_unavailable(req):
    return render(
        req,
        "account.html",
        {
            "title": "Email is temporarily unavailable",
            "info": "New account verification and password reset are paused. "
            "Existing accounts can still sign in. Contact your project coordinator for help.",
            "show_signin": True,
        },
        status=503 if req.method == "POST" else 200,
    )


class SitePasswordResetView(PasswordResetView):
    def dispatch(self, request, *args, **kwargs):
        if not settings.EMAIL_DELIVERY_ENABLED:
            return email_unavailable(request)
        return super().dispatch(request, *args, **kwargs)


def register(req):
    if not settings.EMAIL_DELIVERY_ENABLED:
        return email_unavailable(req)
    if req.method == "POST":
        email = req.POST.get("email", "").strip().lower()
        try:
            validate_email(email)
            require(len(email) <= 150)
        except (ValidationError, ValueError):
            messages.error(req, "Enter a valid email address.")
        else:
            if not User.objects.filter(
                Q(username__iexact=email) | Q(email__iexact=email)
            ).exists():
                token = signing.dumps(email, salt="buyer")
                send_mail(
                    "Create your buyer account",
                    "Open this link within one hour to set your password. "
                    + settings.SITE_URL
                    + "/activate/"
                    + token
                    + "/",
                    None,
                    [email],
                )
            return sent(req)
    return render(
        req, "account.html", dict(title="Create a buyer account", register=True)
    )


def activate(req, token):
    try:
        email = signing.loads(token, salt="buyer", max_age=3600)
    except signing.BadSignature:
        raise Http404
    if User.objects.filter(Q(username__iexact=email) | Q(email__iexact=email)).exists():
        return redirect("/login/")
    user = User(username=email, email=email)
    form = SetPasswordForm(user, req.POST or None)
    if req.method == "POST" and form.is_valid():
        try:
            form.save()
        except IntegrityError:
            return redirect("/login/")
        login(req, user)
        return redirect("/projects/")
    return render(req, "account.html", dict(title="Choose your password", form=form))


def home(req, code="cy"):
    b = brand_for(req, code)
    products = Product.objects.filter(brand=b, active=True).order_by("pk")
    published = list(products)
    cats = sorted({p.category for p in published}, key=str.casefold)
    collections = sorted(
        {c for p in published for c in split(p.collections)}, key=str.casefold
    )
    finishes = sorted(
        {f for p in published for f in split(p.finishes)}, key=str.casefold
    )
    category_tiles = [
        (category, next(p for p in published if p.category == category))
        for category in cats
    ]
    q = req.GET.get("q", "").strip()[:120]
    cat = req.GET.get("category", "")
    collection = req.GET.get("collection", "")
    finish = req.GET.get("finish", "")
    budget = quantity_or_none(req.GET.get("budget"), 9999999)
    quantity = quantity_or_none(req.GET.get("quantity"), 100000)
    sort = req.GET.get("sort", "recommended")
    if q:
        products = products.filter(
            Q(name__icontains=q)
            | Q(sku__icontains=q)
            | Q(description__icontains=q)
            | Q(category__icontains=q)
            | Q(collections__icontains=q)
        )
    if cat:
        products = products.filter(category=cat)
    if budget is not None:
        products = products.filter(price__lte=budget * 100)
    if quantity:
        products = products.filter(minimum__lte=quantity)
    orderings = {
        "price-low": ("price", "pk"),
        "price-high": ("-price", "pk"),
        "name": ("name", "pk"),
        "newest": ("-pk",),
    }
    if sort in orderings:
        products = products.order_by(*orderings[sort])
    matches = [
        p
        for p in products
        if (not collection or collection in split(p.collections))
        and (not finish or finish in split(p.finishes))
    ]
    sorts = CATALOGUE_SORTS
    page = Paginator(matches, 12).get_page(req.GET.get("page"))
    filtered = any(
        (
            q,
            cat,
            collection,
            finish,
            budget is not None,
            quantity,
            sort != "recommended",
        )
    )
    cy_ranges, cy_techniques, cy_branches = CY_RANGES, CY_TECHNIQUES, CY_BRANCHES
    from .marketing import collections_for, studio_products, suggestions
    from .discovery import published as public_work
    features = collections_for(code)
    studio = studio_products(published)
    by_pk = {p.pk: p for p in published}
    recent_products = [
        by_pk[pk] for pk in req.session.get("seen_" + code, []) if pk in by_pk
    ][:4]
    recommended = suggestions(req, published)
    gallery = public_work(code)
    return render(req, "home.html", locals())


def project_brief(req, code):
    b = brand_for(req, code)
    finishes = BRIEF_FINISHES[code]
    selected_finish = req.GET.get("finish")
    form = ProjectBriefForm(
        req.POST if req.method == "POST" else None,
        items=BRIEF_ITEMS[code],
        finishes=finishes,
        initial={
            "finish": selected_finish if selected_finish in finishes else "Discuss options"
        },
    )
    from .marketing import translate
    language = req.COOKIES.get("store_language", "en")
    for field in form.fields.values():
        field.label = translate(field.label, language)
        if "placeholder" in field.widget.attrs:
            field.widget.attrs["placeholder"] = translate(field.widget.attrs["placeholder"], language)
        if hasattr(field, "choices"):
            field.choices = [(key, translate(label, language)) for key, label in field.choices]
    if req.method == "POST" and form.is_valid():
        data = form.cleaned_data
        summary = "\n".join(
            (
                f"Item: {data['item']}",
                f"Estimated quantity: {data['quantity']}",
                f"Branding: {data['finish']}",
                f"Requested delivery: {data['deadline'] or 'To discuss'}",
                data["details"],
            )
        ).strip()
        if req.POST.get("action") == "download":
            response = HttpResponse(
                f"{b} project brief\n\n{summary}\n",
                content_type="text/plain; charset=utf-8",
            )
            response["Content-Disposition"] = f'attachment; filename="{code}-project-brief.txt"'
            response["Cache-Control"] = "private, no-store"
            return response
        req.session["brief_" + code] = summary
        req.session["brief_date_" + code] = data["deadline"].isoformat() if data["deadline"] else ""
        messages.success(req, "Brief saved to this browser’s quote list.")
        return redirect(f"/list/{code}/")
    return render(
        req, "brief.html", {"b": b, "form": form, "cy_branches": CY_BRANCHES}
    )


def photo(req, pk):
    p = get_object_or_404(Product, pk=pk)
    if not p.photo or (not p.active and "catalog" not in roles(req.user, p.brand)):
        raise Http404
    return FileResponse(p.photo.open(), content_type="image/png")


def product(req, pk):
    from . import atelier, sizing

    p = get_object_or_404(Product, pk=pk, active=True)
    b = brand_for(req, p.brand_id)
    key = "cart_" + b.pk
    items = req.session.get(key, [])
    idx = req.GET.get("edit", "")
    editing = (
        idx.isdigit()
        and int(idx) < len(items)
        and items[int(idx)]["product_id"] == p.pk
    )
    opts = items[int(idx)]["options"] if editing else {}
    team_rounds = (
        sizing.product_rounds(req, p) if p.sizes and p.brand_id == "cy" else []
    )
    studio_plan = atelier.scenario(p)
    cuts = atelier.CUTS
    if not editing:
        qty = quantity_or_none(req.GET.get("qty"), 100000)
        if qty:
            opts = {"qty": max(p.minimum, qty)}
        if req.GET.get("finish") in split(p.finishes):
            opts["finish"] = req.GET["finish"]
        if req.method == "GET" and req.GET.get("team"):
            try:
                team_id = uuid.UUID(req.GET["team"])
            except ValueError:
                raise Http404
            team = get_object_or_404(
                sizing.owned(req), pk=team_id, product=p, closed=True
            )
            totals = sizing.tally(team)
            opts = {
                "qty": max(p.minimum, totals["received"]),
                **{"size_" + s: n for s, n in totals["counts"].items()},
            }
    if req.method == "POST":
        try:
            item = configure(p, req.POST)
            if editing:
                items[int(idx)] = item
            else:
                require(len(items) < 30, "Quote list is full.")
                items.append(item)
            req.session[key] = items
            return redirect("/list/" + b.pk + "/")
        except ValueError as e:
            messages.error(req, str(e))
            opts = req.POST
    sizes = [(s, opts.get("size_" + s, 0)) for s in split(p.sizes)]
    colours = split(p.colours)
    finishes = split(p.finishes)
    collections = split(p.collections)
    saved = p.pk in req.session.get("saved_" + b.pk, [])
    candidates = Product.objects.filter(brand=b, active=True).exclude(pk=p.pk)
    from .marketing import studio_products
    studio = studio_products([p])
    history = req.session.get("seen_" + b.pk, [])
    req.session["seen_" + b.pk] = ([p.pk] + [pk for pk in history if pk != p.pk])[:5]
    req.seo_product = p
    related = sorted(
        candidates,
        key=lambda other: (
            other.category != p.category,
            -len(set(collections).intersection(split(other.collections))),
            other.pk,
        ),
    )[:3]
    return render(req, "product.html", locals())


def shortlist(req, code):
    b = brand_for(req, code)
    key = "saved_" + code
    ids = req.session.get(key, [])
    active = Product.objects.filter(brand=b, active=True)
    if req.method == "POST":
        p = get_object_or_404(
            active, pk=quantity_or_none(req.POST.get("product"), 9999999999)
        )
        action = req.POST.get("action")
        if action == "save" and p.pk not in ids:
            if len(ids) >= 12:
                messages.warning(req, "Your shortlist holds up to 12 products.")
            else:
                ids.append(p.pk)
                messages.success(req, f"{p.name} added to your shortlist.")
        elif action == "remove" and p.pk in ids:
            ids.remove(p.pk)
        req.session[key] = ids
        return redirect(
            f"/product/{p.pk}/" if req.POST.get("return") == "product" else req.path
        )
    products_by_id = active.in_bulk(ids)
    products = [products_by_id[pk] for pk in ids if pk in products_by_id]
    if len(products) != len(ids):
        req.session[key] = [p.pk for p in products]
    selected = set(req.GET.getlist("compare")[:12])
    comparison = [p for p in products if str(p.pk) in selected]
    compare_error = bool(selected) and not 2 <= len(comparison) <= 4
    return render(req, "shortlist.html", locals())


def cart(req, code):
    from .atelier import custom
    b = brand_for(req, code)
    key = "cart_" + code
    items = req.session.get(key, [])
    if req.method == "POST":
        if "clear_brief" in req.POST:
            req.session.pop("brief_" + code, None)
            req.session.pop("brief_date_" + code, None)
            return redirect(req.path)
        idx = req.POST.get("remove", "")
        if idx.isdigit() and int(idx) < len(items):
            items.pop(int(idx))
            req.session[key] = items
        return redirect(req.path)
    saved_brief = req.session.get("brief_" + code, "")
    saved_date = req.session.get("brief_date_" + code, "")
    if saved_date and saved_date < timezone.localdate().isoformat():
        saved_date = ""
    estimate = sum(x["qty"] * x["estimate"] for x in items)
    instant = bool(items) and all(
        x["options"]["finish"] == "Plain"
        and not custom(x["options"])
        and Product.objects.filter(
            pk=x["product_id"], instant=True, active=True
        ).exists()
        for x in items
    )
    linked = (
        Order.objects.filter(buyer=req.user).order_by("-created")[:50]
        if req.user.is_authenticated
        else []
    )
    sales = "sales" in roles(req.user, b)
    from .discovery import GuestForm
    guest_form = GuestForm(initial={"deadline": saved_date, "brief": saved_brief})
    token = req.session.setdefault("submit_" + code, str(uuid.uuid4()))
    return render(req, "cart.html", locals())


@login_required
@require_POST
def submit(req, code):
    b = brand_for(req, code)
    key = "cart_" + code
    token = req.session.get("submit_" + code)
    try:
        require(
            token and token == req.POST.get("submission"),
            "Refresh the quote list before submitting.",
        )
        buyer = None
        if req.POST.get("buyer"):
            if "sales" not in roles(req.user, b):
                raise PermissionDenied
            buyer = User.objects.filter(
                username__iexact=req.POST["buyer"].strip(), is_active=True
            ).first()
            require(buyer, "Ask the buyer to register first.")
        with transaction.atomic():
            o = checkout(
                req.user, b, req.session.get(key, []), req.POST, req.FILES, buyer
            )
            o.submission = token
            from .marketing import apply_referral

            apply_referral(req, o)
            o.save(update_fields=["submission", "referral"])
        req.session.pop(key, None)
        req.session.pop("submit_" + code, None)
        req.session.pop("brief_" + code, None)
        req.session.pop("brief_date_" + code, None)
        return redirect("/order/" + str(o.pk) + "/")
    except (ValueError, IntegrityError) as e:
        messages.error(
            req,
            (
                str(e)
                if isinstance(e, ValueError)
                else "Already submitted. Check your projects."
            ),
        )
        return redirect("/list/" + code + "/")


@login_required
@require_POST
def reorder(req, pk):
    o = get_object_or_404(Order, pk=pk, buyer=req.user)
    key = "cart_" + o.brand_id
    items = req.session.get(key, [])[:]
    for l in o.lines.select_related("product"):
        try:
            require(l.product.active and len(items) < 30, "Unavailable or list full.")
            items.append(configure(l.product, l.options))
        except ValueError:
            messages.warning(
                req,
                "Review "
                + l.name
                + " manually. Its options changed or the list is full.",
            )
    req.session[key] = items
    return redirect("/list/" + o.brand_id + "/")


@login_required
def projects(req):
    from .models import Referral

    orders = Order.objects.filter(buyer=req.user).with_workflow().order_by("-created")
    referral = Referral.objects.filter(buyer=req.user).first()
    completed = (
        orders.filter(closed=True, cancelled=False)
        .exclude(source="Demo training")
        .count()
    )
    referred = (
        Order.objects.filter(referral=referral, closed=True, cancelled=False)
        .exclude(buyer=req.user)
        .exclude(source="Demo training")
        .count()
        if referral
        else 0
    )
    links = (
        [
            (label, settings.STOREFRONT_URL + f"/invite/{key}/{referral.pk}/")
            for key, label in BRANDS
        ]
        if referral
        else []
    )
    return render(
        req,
        "projects.html",
        dict(
            orders=orders,
            completed=completed,
            referred=referred,
            links=links,
            points=(completed * 10 + referred * 5),
        ),
    )


def scope(req, pk):
    o = get_object_or_404(
        Order.objects.select_related("brand", "buyer", "owner"), pk=pk
    )
    rs = roles(req.user, o.brand)
    buyer = o.buyer_id == req.user.pk
    if not rs and not buyer:
        raise Http404
    req.brand_code = o.brand_id
    return o, rs, buyer


def navigation(req, b, role, revision=None):
    rs = roles(req.user, b)
    return dict(
        revision=revision or live.stamp(req.user, b.pk, role, rs),
        **live.feed(req.user, b.pk, rs),
        b=b,
        role=role,
        nav=[(k, v) for k, v in ROLES.items() if k in rs],
        stores=[x for x in Brand.objects.all() if role in roles(req.user, x)],
        title=ROLES.get(role, "Order desk"),
    )


@login_required
def order(req, pk):
    from .operations import checkpoints, PHOTO_TEAMS, LABEL_TEAMS

    o, rs, buyer = scope(req, pk)
    if req.headers.get("X-Progress-Version"):
        if not buyer or not o.accepted:
            raise Http404
        if str(o.version) == req.headers["X-Progress-Version"]:
            return HttpResponse(status=204)
        current = Order.objects.with_workflow().get(pk=pk)
        return JsonResponse(
            dict(
                version=current.version,
                status=current.status,
                deadline=str(current.promised or current.deadline),
                promised=bool(current.promised),
                checkpoints=checkpoints(current.lines.all()),
            )
        )
    role = req.GET.get(
        "role", "buyer" if buyer else next((k for k in ROLES if k in rs), "")
    )
    if role not in rs and not (role == "buyer" and buyer):
        raise PermissionDenied
    ctx = (
        navigation(req, o.brand, role)
        if role != "buyer"
        else {"role": "buyer", "b": o.brand}
    )
    lines = list(
        o.lines.select_related("product").prefetch_related("shipments").order_by("pk")
    )
    photos = (
        o.photos.order_by("-pk")
        if role in PHOTO_TEAMS
        else (
            o.photos.filter(role="make", shared=True).order_by("-pk")
            if role == "buyer"
            else []
        )
    )
    milestones = (
        ("Quotation", o.accepted),
        ("Approvals & planning", o.released),
        (
            "Production & QC",
            o.released and all(line.shipped == line.qty for line in lines),
        ),
        ("Dispatch & delivery", o.closed),
    )
    current = next((index for index, (_, done) in enumerate(milestones) if not done), len(milestones))
    workflow_steps = [
        (label, "done" if done else "current" if index == current else "upcoming")
        for index, (label, done) in enumerate(milestones)
    ]
    events = o.events.order_by("-pk")
    if role not in ["manager", "audit"]:
        events = (
            events.filter(public=True) if role == "buyer" else events.filter(role=role)
        )
    reps = (
        [
            u
            for u in User.objects.filter(is_active=True)
            .filter(Q(is_superuser=True) | Q(grant__brand=o.brand, grant__role="sales"))
            .distinct()
        ]
        if role == "sales"
        else []
    )
    return render(
        req,
        "order.html",
        dict(
            ctx,
            o=o,
            lines=lines,
            photos=photos,
            show_labels=role in LABEL_TEAMS,
            checkpoints=checkpoints(lines),
            events=events[:80],
            workflow_steps=workflow_steps,
            reps=reps,
            quote=(
                None
                if role == "buyer" and o.quote and not o.quote.reviewed
                else o.quote
            ),
            history_quotes=(
                o.quotes.filter(reviewed=True) if role == "buyer" else o.quotes.all()
            ),
            expiry=(timezone.localdate() + timedelta(days=14)).isoformat(),
            materials=requirements(o) if role in ["buy", "stock", "plan"] else [],
            commercial=role in ["buyer", "sales", "finance", "manager"],
            artwork=role in ["buyer", "art", "plan", "make", "qc"],
            active=not (o.closed or o.cancelled),
        ),
    )


@login_required
@require_POST
def update(req, pk):
    o, rs, buyer = scope(req, pk)
    role = req.POST.get("role", "buyer")
    if role != ACTIONS.get(req.POST.get("action")):
        raise PermissionDenied
    try:
        if req.POST.get("action") == "inspect":
            checks = ("check_item", "check_finish", "check_packing")
            require(
                all(req.POST.get(key) == "yes" for key in checks),
                "Complete all three inspection checks.",
            )
        if req.POST.get("action") == "ship":
            require(req.POST.get("packed"), "Confirm the packed count.")
        transition(pk, req.user, req.POST, req.FILES)
        messages.success(req, "Saved. Related department queues are updated.")
    except (ValueError, IntegrityError) as e:
        messages.error(
            req,
            (
                str(e)
                if isinstance(e, ValueError)
                else "This entry conflicts with an existing record."
            ),
        )
    return redirect("/order/" + str(pk) + "/?role=" + role)


@login_required
def asset(req, pk, kind, item):
    o, rs, buyer = scope(req, pk)
    if kind == "logo" and (buyer or rs & {"art", "sales"}):
        f = o.logo
    elif kind == "proof":
        p = get_object_or_404(Proof, pk=item, line__order=o)
        if not (
            buyer
            or rs & {"art", "plan"}
            or (
                rs & {"make", "qc"}
                and o.released
                and not o.hold
                and p == p.line.proof
                and p.status == "approved"
            )
        ):
            raise Http404
        f = p.image
    else:
        raise Http404
    if not f:
        raise Http404
    return FileResponse(f.open(), content_type="image/png")


@login_required
def document(req, pk, kind, item):
    o, rs, buyer = scope(req, pk)
    if kind in ["quote", "invoice"] and (buyer or rs & {"sales", "finance", "manager"}):
        q = get_object_or_404(Quote, pk=item, order=o)
        if not q.reviewed and not rs & {"sales", "finance", "manager"}:
            raise Http404
        if kind == "invoice" and not q.accepted_at:
            raise Http404
        return pdf(o, kind, q)
    if kind == "job" and rs & {"plan", "make", "qc"} and o.released and not o.hold:
        return pdf(o, kind, None)
    if kind == "delivery" and (buyer or rs & {"ship", "care", "sales"}):
        return pdf(o, kind, get_object_or_404(Shipment, pk=item, line__order=o))
    raise Http404


@login_required
@require_safe
def training(req, code):
    """Render a self-contained exercise with no live workflow or customer data."""
    seller = get_object_or_404(Brand, pk=code)
    teams = roles(req.user, seller)
    if not teams:
        raise PermissionDenied
    team = next(k for k in ROLES if k in teams)
    return render(
        req,
        "training.html",
        {
            "seller": seller,
            "team": team,
            "brand_key": code,
        },
    )


@login_required
def campaign(req, code):
    from .forms import CampaignForm

    b = brand_for(req, code)
    if "catalog" not in roles(req.user, b):
        raise PermissionDenied
    form = CampaignForm(req.POST if req.method == "POST" else None, instance=b)
    if req.method == "POST" and form.is_valid():
        with transaction.atomic():
            b.save(update_fields=form._meta.fields)
            event(None, req.user, "catalog", "Storefront branding updated", brand=b)
        messages.success(req, "Storefront updated.")
        return redirect(req.path)
    published = list(Product.objects.filter(brand=b, active=True).order_by("pk"))
    from collections import Counter

    titles = Counter(p.name.casefold().strip() for p in published)
    checks = []
    for p in published:
        issues = []
        if titles[p.name.casefold().strip()] > 1:
            issues.append("Duplicate title")
        if not p.description.strip():
            issues.append("Missing search description")
        elif len(p.description) > 158:
            issues.append("Description trimmed after 158 characters")
        if not p.photo and p.image == "placeholder":
            issues.append("Placeholder image")
        if not p.collections:
            issues.append("Missing use case")
        checks.append((p, issues))
    return render(
        req,
        "campaign.html",
        dict(
            form=form,
            checks=checks,
            analytics=bool(settings.GA_MEASUREMENT_ID),
            verification=bool(settings.SEARCH_CONSOLE_TOKEN),
            **navigation(req, b, "catalog"),
        ),
    )


@login_required
def desk(req, code=None, role=None):
    if not code:
        b = next((x for x in Brand.objects.all() if roles(req.user, x)), None)
        if not b:
            raise PermissionDenied
        role = next(k for k in ROLES if k in roles(req.user, b))
        return redirect(f"/staff/{b.pk}/{role}/")
    partial = "X-Desk-Revision" in req.headers
    if partial:
        # Background requests must never overwrite cart or active seller sessions.
        b = get_object_or_404(Brand, pk=code)
        req.brand_code = code
    else:
        b = brand_for(req, code)
    visible_roles = roles(req.user, b)
    if role not in visible_roles:
        raise PermissionDenied
    revision = live.stamp(req.user, code, role, visible_roles)
    if partial and req.headers["X-Desk-Revision"] == revision:
        return HttpResponse(status=204)
    if partial and req.headers.get("X-Desk-Inbox") == "only":
        return render(
            req,
            "inbox.html",
            dict(revision=revision, **live.feed(req.user, code, visible_roles)),
        )
    ctx = navigation(req, b, role, revision)
    ctx["work_revision"] = revision.split(".")[0]
    ctx["shell_template"] = "snapshot.html" if partial else "base.html"
    today = timezone.localdate()
    description, instructions, handoff = DEPARTMENT_GUIDANCE[role]
    ctx.update(
        department_description=description,
        department_instructions=instructions,
        handoffs=[(key, ROLES[key], key in visible_roles) for key in handoff],
        desk_date=today,
        can_check_planning="plan" in visible_roles,
    )
    focus = req.GET.get("focus", "")
    if role == "catalog":
        products = list(Product.objects.filter(brand=b).order_by("-active", "name"))
        board = dashboard.catalogue(products).finish(focus)
        ctx.update(board=board, products=[p for p in products if board.matches(p)])
        return render(req, "desk.html", ctx)
    if role == "audit":
        events = list(Event.objects.filter(brand=b).select_related("actor", "order").order_by("-pk")[:100])
        board = dashboard.audit(events, today).finish(focus)
        ctx.update(
            board=board,
            grants=Grant.objects.filter(brand=b).select_related("user").order_by("role","user__username"),
            audit=[e for e in events if board.matches(e)],
        )
        return render(req, "desk.html", ctx)

    qs = Order.objects.filter(brand=b).with_workflow().order_by("deadline", "-created")
    if role in ("stock", "buy"):
        qs = qs.prefetch_related("purchases__stock")
        ctx["stocks"] = list(Stock.objects.filter(brand=b).order_by("sku"))
    elif role == "care":
        qs = qs.prefetch_related("purchases")
    week_end = today + timedelta(days=7)
    query = req.GET.get("q", "").strip()[:120]
    rows = []
    for o in qs:
        tasks = o.tasks
        status = o.status
        due = o.promised or o.deadline
        active = not (o.closed or o.cancelled)
        rows.append(
            dict(
                o=o,
                tasks=tasks,
                status=status,
                mine=role in tasks,
                due=due,
                active=active,
                late=active and due < today,
                near=active and today <= due <= week_end,
            )
        )
    mode = req.GET.get("show", "all")
    stage = req.GET.get("stage", "")
    source = req.GET.get("source", "")
    stages = sorted({x["status"] for x in rows})
    sources = sorted({x["o"].source for x in rows if x["o"].source})
    if mode not in {"all", "mine", "late", "soon", "open"}:
        mode = "all"
    search = query.lower()
    scoped = [
        x
        for x in rows
        if (
            not search
            or search in f'{x["o"].ref} {x["o"].company} {x["o"].owner or ""}'.lower()
        )
        and (not stage or x["status"] == stage)
        and (not source or x["o"].source == source)
    ]
    board = dashboard.order_board(role, scoped, today, ctx.get("stocks")).finish(focus)
    from .operations import workbench
    from .insights import guidance

    ctx.update(workbench(b, role, ctx["stocks"] if role == "stock" else scoped, today))
    ctx.update(guidance(b, role, scoped, today, ctx.get("stocks", ())))
    matching = [x for x in scoped if board.matches(x["o"])]
    shown = [
        x for x in matching if (
            mode == "all"
            or (mode == "mine" and x["mine"])
            or (mode == "late" and x["late"])
            or (mode == "soon" and x["near"])
            or (mode == "open" and x["active"])
        )
    ]
    shown.sort(key=lambda x: (not x["mine"], x["due"]))
    ctx.update(
        board=board,
        rows=Paginator(shown, 25).get_page(req.GET.get("page")),
        query=query,
        mode=mode,
        stages=stages,
        stage=stage,
        sources=sources,
        source=source,
        visible_count=len(shown),
        count=len(matching),
        mine=sum(x["mine"] for x in matching),
        late=sum(x["late"] for x in matching),
        opened=sum(x["active"] for x in matching),
        soon=sum(x["near"] for x in matching),
    )
    if role == "make":
        released_lines = [
            line
            for row in rows
            if row["active"] and row["o"].released and not row["o"].hold
            for line in row["o"].lines.all()
        ]
        ctx["production_totals"] = (
            ("Units to make", sum(line.remaining for line in released_lines)),
            ("Units in rework", sum(line.failed for line in released_lines)),
            ("Units awaiting inspection", sum(line.pending for line in released_lines)),
        )
    if role in ["manager", "finance"]:
        confirmed = [x["o"] for x in scoped if x["o"].accepted and not x["o"].cancelled]
        ctx.update(
            value=sum(o.total for o in confirmed),
            balance=sum(o.balance for o in confirmed),
            confirmed=len(confirmed),
        )
    if role == "manager":
        ctx["portfolio"] = []
        for seller in Brand.objects.all():
            if "manager" not in roles(req.user, seller):
                continue
            orders = list(
                Order.objects.filter(
                    brand=seller, accepted=True, cancelled=False
                ).with_workflow()
            )
            costed = [x.quote for x in orders if x.quote.cost]
            ctx["portfolio"].append(
                dict(
                    brand=seller,
                    count=len(orders),
                    revenue=sum(x.total for x in orders),
                    balance=sum(x.balance for x in orders),
                    costed=len(costed),
                    margin=sum(
                        x.amount - x.snapshot["extras"]["tax"] - x.cost for x in costed
                    ),
                    rework=sum(l.failed for x in orders for l in x.lines.all()),
                )
            )
    if role == "sales":
        ctx["accounts"] = (
            qs.values("company", "buyer__email")
            .annotate(projects=m.Count("pk"))
            .order_by("company")
        )
    return render(req, "desk.html", ctx)


@login_required
def catalog(req, code, pk):
    b = brand_for(req, code)
    if "catalog" not in roles(req.user, b):
        raise PermissionDenied
    p = (
        get_object_or_404(Product, pk=pk, brand=b)
        if pk
        else Product(brand=b, sku=code + "-" + uuid.uuid4().hex[:8])
    )
    form = ProductForm(req.POST or None, req.FILES or None, instance=p)
    if req.method == "POST" and form.is_valid():
        with transaction.atomic():
            if form.cleaned_data["picture"]:
                p.photo = form.cleaned_data["picture"]
            form.save()
            event(
                None,
                req.user,
                "catalog",
                "Product saved",
                f"{p.sku} · {p.name} · {money(p.price)} · published {p.active}",
                brand=b,
            )
        return redirect(f"/staff/{code}/catalog/")
    return render(
        req, "catalog.html", dict(form=form, p=p, **navigation(req, b, "catalog"))
    )


@login_required
@require_POST
def inventory(req, code):
    b = brand_for(req, code)
    if "stock" not in roles(req.user, b):
        raise PermissionDenied
    try:
        with transaction.atomic():
            s, _ = Stock.objects.get_or_create(brand=b, sku=text(req.POST, "sku", 250))
            s = Stock.objects.select_for_update().get(pk=s.pk)
            delta = number(req.POST.get("delta"), -100000, 100000)
            require(delta)
            why = text(req.POST, "reason")
            move(s, req.user, None, delta, 0, why)
            event(
                None,
                req.user,
                "stock",
                "Inventory adjustment",
                f"{s.sku} · {delta} · {why}",
                brand=b,
            )
            messages.success(req, "Stock updated.")
    except ValueError as e:
        messages.error(req, str(e))
    return redirect(f"/staff/{code}/stock/")


@login_required
def export(req, code):
    b = brand_for(req, code)
    if not roles(req.user, b) & {"finance", "manager"}:
        raise PermissionDenied
    res = HttpResponse(content_type="text/csv")
    res["Content-Disposition"] = 'attachment; filename="orders.csv"'
    writer = csv.writer(res)
    writer.writerow(
        ["Order", "Company", "Total sen", "Received sen", "Balance sen", "Status"]
    )
    for o in Order.objects.filter(brand=b, accepted=True):
        writer.writerow([o.ref, "'" + o.company, o.total, o.paid, o.balance, o.status])
    event(None, req.user, "finance", "Order export", brand=b)
    return res
