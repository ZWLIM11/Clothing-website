"""Anonymous size assignments with a separate organiser role."""

import secrets
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_http_methods
from .models import Product, SizeRound, SizeVote
from .workflow import split, number
from .views import brand_for

COOKIE = "size_device"


def identity(req):
    # This cookie grants anonymous organisers access to totals, never to an order.
    if not hasattr(req, "round_cookie"):
        req.round_cookie = req.COOKIES.get(COOKIE) or secrets.token_urlsafe(32)
    return req.round_cookie


def digest(req, scope):
    return salted_hmac(
        "sizing-" + str(scope), identity(req), algorithm="sha256"
    ).hexdigest()


def persist(req, response):
    if req.method == "POST" or not req.COOKIES.get(COOKIE):
        response.set_cookie(
            COOKIE,
            identity(req),
            max_age=15 * 86400,
            httponly=True,
            secure=not settings.DEBUG,
            samesite="Lax",
        )
    response["Referrer-Policy"] = "same-origin"
    return response


def owned(req):
    campaigns = SizeRound.objects.filter(
        expires__gt=timezone.now(), product__active=True
    )
    if req.user.is_authenticated:
        return campaigns.filter(owner=req.user)
    return campaigns.filter(owner=None, browser=digest(req, "owner"))


def tally(c):
    sizes = split(c.product.sizes)
    votes = dict(c.votes.values_list("size").annotate(n=Count("id")))
    counts = {s: votes.get(s, 0) for s in sizes}
    return {
        "counts": counts,
        "received": sum(counts.values()),
        "target": c.target,
        "obsolete": sum(votes.values()) - sum(counts.values()),
        "closed": c.closed,
    }


def product_rounds(req, p):
    return owned(req).filter(product=p).order_by("-expires")[:12]


@never_cache
@require_POST
def start(req, pk):
    p = get_object_or_404(Product, pk=pk, active=True, brand_id="cy")
    if not split(p.sizes):
        raise Http404
    try:
        target = number(req.POST.get("target"), 1, 5000)
    except ValueError as exc:
        return HttpResponse(str(exc), status=400)
    now = timezone.now()
    SizeRound.objects.filter(expires__lte=now).delete()
    if owned(req).count() >= 12:
        return HttpResponse(
            "Delete an earlier size collection before starting another.", status=429
        )
    c = SizeRound.objects.create(
        target=target,
        product=p,
        owner=req.user if req.user.is_authenticated else None,
        browser=digest(req, "owner"),
        expires=now + timedelta(days=14),
    )
    return persist(req, redirect(f"/sizes/{c.pk}/manage/"))


@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def manage(req, pk):
    qs = owned(req)
    if req.method == "POST":
        qs = qs.select_for_update()
    c = get_object_or_404(qs, pk=pk)
    p = c.product
    if req.method == "POST":
        action = req.POST.get("action")
        if action == "delete":
            c.delete()
            return redirect(f"/product/{p.pk}/")
        if action not in ("close", "reopen"):
            return HttpResponse(status=400)
        c.closed = action == "close"
        c.save(update_fields=["closed"])
        return redirect(req.path)
    totals = tally(c)
    if req.GET.get("summary"):
        return JsonResponse(totals)
    b = brand_for(req, p.brand_id)
    link = req.build_absolute_uri(f"/sizes/{c.pk}/")
    if not settings.DEBUG:
        link = settings.STOREFRONT_URL + f"/sizes/{c.pk}/"
    return persist(
        req,
        render(
            req, "sizes.html", dict(b=b, c=c, p=p, link=link, manager=True, **totals)
        ),
    )


@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def respond(req, pk):
    qs = SizeRound.objects.filter(expires__gt=timezone.now(), product__active=True)
    if req.method == "POST":
        qs = qs.select_for_update()
    c = get_object_or_404(qs, pk=pk)
    p = c.product
    b = brand_for(req, p.brand_id)
    sizes = split(p.sizes)
    who = digest(req, pk)
    vote = c.votes.filter(participant=who).first()
    full = not vote and c.votes.count() >= c.target
    if req.method == "POST":
        if c.closed or full:
            return HttpResponse("This collection is closed or full.", status=409)
        value = req.POST.get("size", "")
        if req.POST.get("remove") and vote:
            vote.delete()
        elif value in sizes:
            SizeVote.objects.update_or_create(
                campaign=c, participant=who, defaults={"size": value}
            )
        else:
            return HttpResponse("Choose an available size.", status=400)
        return persist(req, redirect(req.path))
    return persist(
        req,
        render(
            req, "sizes.html", dict(b=b, p=p, c=c, sizes=sizes, choice=vote, full=full)
        ),
    )
