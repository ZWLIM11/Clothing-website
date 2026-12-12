"""Public catalogue routes, merchandising and opt-in measurement."""

import re
from pathlib import Path

from django.conf import settings
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils.html import format_html, format_html_join
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .models import BRANDS, Product, Referral
from .workflow import split

# Copy is editorial. Prices, availability, sizes and recommendations use live products.
LANDINGS = {
    "cy": {
        "restaurant-uniforms": (
            "Restaurant uniforms",
            "Compare service polos and shirts for dining rooms, cafés and event crews.",
            "Team uniforms",
            "item1.jpg",
        ),
        "office-uniforms": (
            "Office uniforms",
            "Try a button-down shirt for the office. Coordinate sizes and chest branding before ordering.",
            "Office teams",
            "item2.jpg",
        ),
        "factory-uniforms": (
            "Factory uniforms",
            "Plan a durable workshop layer for factory teams and ask Sales about sizing samples.",
            "Industrial teams",
            "item3.jpg",
        ),
        "custom-uniforms-malaysia": (
            "Custom uniforms in Malaysia",
            "Choose a uniform for your team, compare logo finishes and plan sizes for each department.",
            "Team uniforms",
            "cy.jpg",
        ),
        "hotel-uniforms": (
            "Hotel & front desk uniforms",
            "Match a tailored shirt to your front desk, concierge or restaurant team. Compare collar styles and leave room for a name badge.",
            "Front of house",
            "item2.jpg",
        ),
        "workshop-uniforms": (
            "Workshop uniforms",
            "Explore work jackets and plan pockets, sleeve length and logo placement with your production team.",
            "Industrial teams",
            "item3.jpg",
        ),
        "corporate-events": (
            "Corporate event uniforms",
            "Choose polos for your crew. Add the event date and separate sizes for each team to your brief.",
            "Events",
            "item1.jpg",
        ),
    },
    "mg": {
        "corporate-gifts-kuala-lumpur": (
            "Corporate gifts in Kuala Lumpur",
            "Compare client gifts by budget, recipient count and print finish. Add your delivery postcode for a tailored quote.",
            "Client gifts",
            "mg.jpg",
        ),
        "new-hire-kits": (
            "New hire welcome kits",
            "Build a first-day set around a notebook or tumbler. Include your welcome message and delivery date.",
            "Onboarding",
            "item7.jpg",
        ),
        "chinese-new-year": (
            "Chinese New Year gifts",
            "Plan a client thank-you set with a festive sleeve and a greeting card. Ask about packing and split deliveries.",
            "Client gifts",
            "item6.jpg",
        ),
        "hari-raya": (
            "Hari Raya gifts",
            "Pair a reusable tote with useful desk essentials and include your Raya greeting in the brief.",
            "Everyday essentials",
            "item5.jpg",
        ),
        "christmas": (
            "Christmas gift sets",
            "Choose a reusable gift for your year-end celebration. Share your recipient count and preferred wrapping.",
            "Onboarding",
            "item4.jpg",
        ),
        "events": (
            "Event giveaways",
            "Compare practical take-home gifts for exhibitions, conferences and staff appreciation days.",
            "Events",
            "item5.jpg",
        ),
    },
}
LEXICON = {}
for line in (
    Path(__file__).with_name("storefront.txt").read_text(encoding="utf8").splitlines()
):
    if line.strip():
        english, ms, zh = line.split("|")
        LEXICON[english] = {"ms": ms, "zh": zh}


def translate(value, lang):
    return LEXICON.get(str(value), {}).get(lang, value)


@require_POST
def language(req):
    dest = req.POST.get("next", "/")
    if not dest.startswith("/") or not url_has_allowed_host_and_scheme(
        dest, allowed_hosts=set()
    ):
        dest = "/"
    response = redirect(dest)
    code = req.POST.get("language", "en")
    if code in {"en", "ms", "zh"}:
        response.set_cookie(
            "store_language",
            code,
            max_age=31536000,
            samesite="Lax",
            secure=not settings.DEBUG,
        )
    return response


def collections_for(code):
    return [(slug, *row) for slug, row in LANDINGS[code].items()]


def collection(req, code, slug):
    from .views import brand_for

    b = brand_for(req, code)
    if slug not in LANDINGS.get(code, {}):
        raise Http404
    heading, copy, use, photo = LANDINGS[code][slug]
    products = [
        p
        for p in Product.objects.filter(brand=b, active=True).order_by("pk")
        if use in split(p.collections)
    ]
    return render(
        req,
        "collection.html",
        dict(
            b=b,
            heading=heading,
            copy=copy,
            photo=photo,
            products=products,
            features=[row for row in collections_for(code) if row[0] != slug],
        ),
    )


def suggestions(req, products):
    if not products:
        return []
    code = products[0].brand_id
    recent = req.session.get("saved_" + code, []) + req.session.get("seen_" + code, [])
    recent.extend(i["product_id"] for i in req.session.get("cart_" + code, []))
    chosen = [p for p in products if p.pk in recent]
    if not chosen:
        return []
    uses = {c for p in chosen for c in split(p.collections)}

    def score(p):
        return (
            sum(p.category == x.category for x in chosen),
            len(uses.intersection(split(p.collections))),
        )

    return sorted(
        [p for p in products if p not in chosen and any(score(p))],
        key=score,
        reverse=True,
    )[:3]


def studio_products(products):
    result = []
    for p in products:
        image = (
            p.image
            if not p.photo and p.image in {"item" + str(i) for i in range(8)}
            else ""
        )
        result.append(
            dict(
                id=p.pk,
                brand=p.brand_id,
                sku=p.sku,
                name=p.name,
                photo=p.picture,
                model=image,
                price=p.price,
                minimum=p.minimum,
                tiers=p.tiers,
                finishes=split(p.finishes),
                  uses=split(p.collections),
                colours=split(p.colours),
            )
        )
    return sorted(result, key=lambda p: p["model"] not in ("item0", "item7"))[:8]


def public_context(req, code, staff):
    path = req.path
    public = path == "/" or path.startswith(
        (
            "/shop/",
            "/product/",
            "/brief/",
            "/portfolio/",
            "/build-a-gift/",
            "/lookbook/",
        )
    )
    req.store_public = public
    lang = req.COOKIES.get("store_language", "en")
    if lang not in ("en", "ms", "zh") or path.startswith(
        ("/staff/", "/order/", "/catalog/")
    ):
        lang = "en"
    data = dict(
        lang=lang,
        shop_page=public,
        strings={k: v[lang] for k, v in LEXICON.items()} if lang != "en" else {},
    )
    if not public:
        return data
    seller = dict(BRANDS).get(code, "")
    title, desc, _, photo = next(iter(LANDINGS.get(code, LANDINGS["cy"]).values()))
    picture = "/static/" + photo
    slug = path.rstrip("/").split("/")[-1]
    if slug in LANDINGS.get(code, {}):
        title, desc, _, photo = LANDINGS[code][slug]
        picture = "/static/" + photo
    elif path.startswith("/lookbook/"):
        title, desc = (
            "Product finder",
            "Compare products by occasion, budget, quantity and finish.",
        )
    elif hasattr(req, "seo_product"):
        product = req.seo_product
        title, desc, picture = product.name, product.description, product.picture
    elif path.startswith("/portfolio/"):
        title, desc = (
            "Project gallery",
            "Explore sample designs and approved customer work.",
        )
    elif path.startswith("/build-a-gift/"):
        title, desc = (
            "Build a gift box",
            "Choose a budget per person and combine gifts for your team.",
        )
    elif path.startswith("/brief/"):
        title, desc = (
            "Project brief",
            "Share quantities, branding preferences and delivery dates for a quotation.",
        )
    origin = settings.STOREFRONT_URL
    canonical = origin + (path if path != "/" else "/shop/cy/")
    token = settings.SEARCH_CONSOLE_TOKEN
    ga = settings.GA_MEASUREMENT_ID
    req.store_analytics = bool(not staff and re.fullmatch(r"G-[A-Z0-9]{6,18}", ga))
    contact = getattr(req, "store_chat", "").lstrip("+")
    data.update(
        seo_title=translate(title, lang),
        meta_description=translate(desc, lang),
        social_image=origin + picture,
        canonical=canonical,
        ga=ga if req.store_analytics else "",
        verification=token if re.fullmatch(r"[a-zA-Z0-9_-]{10,180}", token) else "",
        wa_number=(
            contact if re.fullmatch(r"[1-9][0-9]{7,14}", contact) else "60173084188"
        ),
        wa_greeting={"en": "Hello ", "ms": "Salam ", "zh": "你好，"}[lang]
        + seller
        + ", ",
    )
    return data


def sitemap(req):
    paths = ["/build-a-gift/"]
    for code, _ in BRANDS:
        paths.extend(
            [
                f"/shop/{code}/",
                f"/portfolio/{code}/",
                f"/brief/{code}/",
                f"/lookbook/{code}/",
            ]
        )
        paths.extend(f"/shop/{code}/collections/{slug}/" for slug in LANDINGS[code])
    paths.extend(
        f"/product/{pk}/"
        for pk in Product.objects.filter(active=True).values_list("pk", flat=True)
    )
    entries = format_html_join(
        "", "<url><loc>{}</loc></url>", ((settings.STOREFRONT_URL + p,) for p in paths)
    )
    return HttpResponse(
        format_html(
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{}</urlset>',
            entries,
        ),
        content_type="application/xml",
    )


def robots(req):
    return HttpResponse(
        "User-agent: *\nDisallow: /staff/\nDisallow: /admin/\nDisallow: /order/\nDisallow: /list/\nDisallow: /received/\nSitemap: "
        + settings.STOREFRONT_URL
        + "/sitemap.xml\n",
        content_type="text/plain",
    )


@require_POST
def referral(req):
    if not req.user.is_authenticated:
        raise Http404
    Referral.objects.get_or_create(buyer=req.user)
    return redirect("/projects/")


def invite(req, code, token):
    if code not in LANDINGS:
        raise Http404
    ref = Referral.objects.filter(pk=token, buyer__is_active=True).first()
    if ref and ref.buyer_id != req.user.pk:
        req.session["invite_" + code] = str(token)
    response = redirect(f"/shop/{code}/")
    response["Referrer-Policy"] = "no-referrer"
    return response


def apply_referral(req, order):
    token = req.session.get("invite_" + order.brand_id)
    if token and not order.owner_id:
        order.referral = (
            Referral.objects.filter(pk=token, buyer__is_active=True)
            .exclude(buyer=order.buyer)
            .first()
        )


def lookbook(req, code):
    from .views import brand_for
    from .catalogue import quantity_or_none

    b = brand_for(req, code)
    active = list(Product.objects.filter(brand=b, active=True).order_by("pk"))
    uses = sorted({s for p in active for s in split(p.collections)})
    finishes = sorted({s for p in active for s in split(p.finishes)})
    qty = quantity_or_none(req.GET.get("qty"), 100000)
    budget = quantity_or_none(req.GET.get("budget"), 9999999)
    use = req.GET.get("use", "")
    finish = req.GET.get("finish", "")
    matches = []
    for p in active:
        if (
            qty
            and qty < p.minimum
            or use
            and use not in split(p.collections)
            or finish
            and finish not in split(p.finishes)
        ):
            continue
        count = qty or p.minimum
        tier = max([int(n) for n in p.tiers if int(n) <= count], default=0)
        unit = p.tiers.get(str(tier), p.price)
        if budget and unit > budget * 100:
            continue
        matches.append((p, count, unit, count * unit))
    if req.GET:
        matches.sort(key=lambda row: row[2])
    return render(
        req,
        "lookbook.html",
        dict(
            b=b,
            uses=uses,
            finishes=finishes,
            qty=qty,
            budget=budget,
            use=use,
            finish=finish,
            matches=matches,
        ),
    )
