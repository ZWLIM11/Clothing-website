"""Order transitions. Lock the order first, then inventory rows in stable SKU order."""

from collections import Counter
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from functools import partial
from io import BytesIO
from PIL import Image, UnidentifiedImageError
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.exceptions import PermissionDenied
from django.db import transaction
from .models import *
from .notifications import deliver_notice
from .push import enqueue
from . import atelier


def require(ok, message="This action is unavailable at the current stage."):
    if not ok:
        raise ValueError(message)


def text(d, key, limit=160, optional=False):
    value = d.get(key, "").strip()
    require(
        (optional or value) and len(value) <= limit,
        f'Check {key.replace("_"," ")} (up to {limit} characters).',
    )
    return value


def number(v, low=1, high=100000):
    try:
        n = int(str(v))
    except (ValueError, TypeError):
        raise ValueError("Enter a whole number.")
    require(low <= n <= high, f"Enter a quantity between {low} and {high}.")
    return n


def amount(v, allow_zero=False):
    try:
        d = Decimal(str(v))
        require(
            d.is_finite()
            and 0 <= d <= 999999999
            and d * 100 == int(d * 100)
            and (allow_zero or d > 0),
            "Use a valid RM amount with up to two decimal places.",
        )
        return int(d * 100)
    except (InvalidOperation, OverflowError):
        raise ValueError("Enter a valid RM amount.")


def day(v, future=True):
    dt = date.fromisoformat(v or "")
    require(not future or dt >= timezone.localdate(), "Choose today or a later date.")
    return dt


def clean_image(file):
    require(file and file.size <= 6000000, "Choose a PNG or JPEG up to 6 MB.")
    try:
        im = Image.open(file, formats=["JPEG", "PNG"])
        require(im.width * im.height <= 16000000, "Image exceeds 16 megapixels.")
        im.load()
        out = BytesIO()
        clean = im.convert("RGBA")
        clean.info.clear()
        clean.save(out, format="PNG")
        return ContentFile(out.getvalue(), name="art.png")
    except (OSError, Image.DecompressionBombError, UnidentifiedImageError):
        raise ValueError("Invalid PNG or JPEG.")


def roles(user, brand):
    if not user.is_authenticated:
        return set()
    if user.is_superuser:
        return set(ROLES)
    return set(
        Grant.objects.filter(user=user, brand=brand).values_list("role", flat=True)
    )


def event(o, u, r, a, detail="", public=False, brand=None):
    e = Event.objects.create(
        order=o,
        brand=o.brand if o else brand,
        actor=u,
        role=r,
        action=a,
        detail=detail,
        public=public,
    )
    if public and o and o.buyer.email:
        notice = Notice.objects.create(event=e)
        if settings.EMAIL_DELIVERY_ENABLED and settings.SEND_NOTICES_ON_COMMIT:
            transaction.on_commit(partial(deliver_notice, notice.pk), robust=True)
    return e


def handoff(e, targets, action=""):
    rows = Handoff.objects.bulk_create(
        [
            Handoff(
                event=e, team=team, message=message[:240],
                exception=(
                    action in {"hold", "case", "report", "revise", "cancel", "withdraw_po", "refund"}
                    or (action == "inspect" and team == "make")
                    or (action == "quote" and team == "manager")
                ),
            )
            for team, message in targets.items()
            if team != e.role
        ]
    )
    if rows:
        enqueue(e, rows)


def split(s):
    return [t.strip() for t in s.split(",") if t.strip()]


def configure(p, d):
    colour = text(d, "colour")
    finish = text(d, "finish")
    require(
        colour in split(p.colours) and finish in split(p.finishes),
        "Choose available options.",
    )
    q = number(d.get("qty"), max(1, p.minimum))
    sizes = {s: number(d.get("size_" + s, 0), 0) for s in split(p.sizes)}
    if sizes:
        require(sum(sizes.values()) == q, "Size quantities must match the total.")
    parts = split(p.components)
    needs = (
        {p.sku + " / " + colour + " / " + s: n for s, n in sizes.items() if n}
        if sizes
        else {p.sku + " / " + colour + " / " + s: q for s in parts or ["unit"]}
    )
    require(all(len(s) <= 250 for s in needs), "Variant identifier too long.")
    spec = " · ".join(
        [colour, finish] + [f"{s} × {n}" for s, n in sizes.items() if n] + parts
    )
    tier = max((int(k) for k in p.tiers if int(k) <= q), default=0)
    lettering = text(d, "lettering", 30, True)
    if lettering:
        require(finish != "Plain", "Select a branding finish for your lettering.")
        spec += " · " + lettering
    extras, labels = atelier.specification(p, d, finish)
    if labels:
        spec += " · " + " · ".join(labels)
    return dict(
        product_id=p.pk,
        name=p.name,
        spec=spec,
        qty=q,
        needs=needs,
        estimate=p.tiers[str(tier)] if tier else p.price,
        options=dict(
            colour=colour,
            finish=finish,
            qty=q,
            **({"lettering": lettering} if lettering else {}),
            **extras,
            **{"size_" + s: n for s, n in sizes.items()},
        ),
    )


def requirements(o, lock=False):
    tally = Counter()
    for l in o.lines.all():
        tally.update(l.needs)
    rows = []
    for sku, n in sorted(tally.items()):
        s, _ = Stock.objects.get_or_create(brand=o.brand, sku=sku)
        if lock:
            s = Stock.objects.select_for_update().get(pk=s.pk)
        incoming = sum(p.outstanding for p in o.purchases.filter(stock=s))
        short = 0 if o.reserved else max(0, n - s.available)
        rows.append(
            dict(
                stock=s,
                need=n,
                incoming=incoming,
                short=short,
                buy=max(0, short - incoming),
            )
        )
    return rows


def move(s, u, o, delta, allocated, why):
    s.on_hand += delta
    s.reserved += allocated
    require(s.on_hand >= s.reserved >= 0, "Insufficient unallocated stock.")
    s.save()
    Movement.objects.create(
        stock=s, order=o, actor=u, delta=delta, allocated=allocated, reason=why
    )


def reserve(o, u):
    require(not o.reserved)
    for x in requirements(o, True):
        require(not x["short"], "Receive missing stock first.")
        move(x["stock"], u, o, 0, x["need"], "Reserve")
    o.reserved = True


def issue_quote(o, d, instant=False, actor=None):
    lines = []
    subtotal = 0
    for l in o.lines.order_by("pk"):
        price = l.estimate if instant else amount(d.get("price_" + str(l.pk)))
        subtotal += price * l.qty
        lines.append(
            dict(name=l.name, spec=l.spec, qty=l.qty, price=price, total=price * l.qty)
        )
    extras = {
        k: 0 if instant else amount(d.get(k, "0"), True)
        for k in ["setup", "freight", "tax", "discount"]
    }
    total = (
        subtotal
        + extras["setup"]
        + extras["freight"]
        + extras["tax"]
        - extras["discount"]
    )
    require(
        total > 0 and 0 <= o.brand.deposit <= 100,
        "Check totals and seller deposit terms.",
    )
    snap = dict(
        lines=lines,
        extras=extras,
        seller=o.brand.seller,
        contact=o.brand.contact,
        terms=o.brand.terms,
        company=o.company,
        address=o.address,
    )
    cost = 0 if instant else amount(d.get("cost", "0"), True)
    require(
        instant or not o.brand.margin_floor or cost > 0,
        "Enter estimated job cost for margin review.",
    )
    revenue = total - extras["tax"]
    reviewed = (
        instant
        or not o.brand.margin_floor
        or ((revenue - cost) * 100 >= revenue * o.brand.margin_floor)
    )
    return Quote.objects.create(
        order=o,
        cost=cost,
        reviewed=reviewed,
        proposed_by=actor,
        revision=o.quotes.count() + 1,
        snapshot=snap,
        amount=total,
        deposit=(total * o.brand.deposit + 99) // 100,
        expiry=(
            timezone.localdate() + timedelta(days=14)
            if instant
            else day(d.get("expiry"))
        ),
    )


def accept(o):
    q = o.quote
    require(
        q and q.reviewed and not o.accepted and q.expiry >= timezone.localdate(),
        "Quote missing, already accepted or expired.",
    )
    q.accepted_at = timezone.now()
    q.save()
    o.accepted = True


@transaction.atomic
def checkout(user, brand, cart, d, files, buyer=None):
    require(cart and len(cart) <= 30, "Add up to 30 products.")
    staff = buyer is not None
    if staff and "sales" not in roles(user, brand):
        raise PermissionDenied
    o = Order.objects.create(
        brand=brand,
        buyer=buyer or user,
        company=text(d, "company", 120),
        address=text(d, "address", 600),
        deadline=day(d.get("deadline")),
        brief=text(d, "brief", 2000, True),
        source=text(d, "source", 60) if staff else "Website",
        owner=user if staff else None,
    )
    instant = d.get("mode") == "instant"
    if d.get("related"):
        try:
            parent = Order.objects.filter(
                pk=uuid.UUID(d["related"]), buyer=o.buyer
            ).first()
        except (ValueError, TypeError):
            parent = None
        require(
            parent and d.get("link_consent") == "yes",
            "Select your own project and confirm linking.",
        )
        o.project = parent.project
    for item in cart:
        p = (
            Product.objects.select_for_update()
            .filter(pk=item["product_id"], brand=brand, active=True)
            .first()
        )
        require(p, "An item is unavailable. Refresh your list.")
        current = configure(p, item["options"])
        require(
            current == item,
            "Product or price changed. Remove the old item and add it again.",
        )
        require(
            not instant
            or (
                not staff
                and p.instant
                and item["options"]["finish"] == "Plain"
                and not atelier.custom(item["options"])
            ),
            "Direct orders require eligible plain items.",
        )
        Line.objects.create(order=o, **current)
    requirements(o, True)
    if instant:
        require(not files.get("logo"), "Custom artwork requires a quote.")
        issue_quote(o, {}, True)
        accept(o)
        reserve(o, user)
        o.plain = True
    if files.get("logo"):
        o.logo = clean_image(files["logo"])
    o.save()
    created = event(
        o,
        user,
        "sales" if staff else "buyer",
        "Direct order confirmed" if instant else "Enquiry received",
        public=True,
    )
    handoff(created, {team: created.action for team in o.tasks})
    return o


ACTIONS = dict(
    assign="sales",
    quote="sales",
    accept="buyer",
    approve="buyer",
    revise="buyer",
    proof="art",
    pay="finance",
    refund="finance",
    credit="finance",
    purchase="buy",
    receive="stock",
    reserve="stock",
    plan="plan",
    release="plan",
    hold="plan",
    make="make",
    repair="make",
    inspect="qc",
    ship="ship",
    deliver="care",
    case="care",
    report="buyer",
    resolve="care",
    close="care",
    cancel="sales",
)
ACTIONS.update(review="manager", followup="sales", withdraw_po="buy")


@transaction.atomic
def transition(pk, u, d, files):
    o = Order.objects.select_for_update().get(pk=pk)
    a = d.get("action")
    r = ACTIONS.get(a)
    if (
        not r
        or (r == "buyer" and o.buyer_id != u.pk)
        or (r != "buyer" and r not in roles(u, o.brand))
    ):
        raise PermissionDenied
    require(
        number(d.get("version"), 0, 10**9) == o.version,
        "This order changed. Review the latest details and retry.",
    )
    require(not o.closed and not o.cancelled)
    if a not in ["assign", "quote", "accept", "cancel", "review", "followup"]:
        require(o.accepted, "Waiting for buyer acceptance.")
    if a in ["make", "repair", "inspect", "ship"]:
        require(
            o.released and not o.hold and o.ready,
            "Work is on hold or release checks are incomplete.",
        )
    if a in ["approve", "revise", "proof", "make", "repair", "inspect", "ship"]:
        l = o.lines.filter(pk=number(d.get("line"), 1, 10**12)).first()
        require(l)
    detail = ""
    public = False
    label = a.title()
    targets = {}
    if a == "assign":
        owner = User.objects.filter(pk=d.get("owner"), is_active=True).first()
        require(
            owner and "sales" in roles(owner, o.brand), "Choose a sales representative."
        )
        o.owner = owner
        detail = owner.username
    elif a == "quote":
        require(not o.accepted)
        q = issue_quote(o, d, actor=u)
        label = (
            f"Quote v{q.revision} issued" if q.reviewed else "Margin review required"
        )
        public = q.reviewed
        if not q.reviewed:
            targets["manager"] = "Check the quotation margin"
    elif a == "review":
        q = o.quote
        require(
            q and not q.reviewed and q.proposed_by_id != u.pk,
            "A different manager must review this quote.",
        )
        q.reviewed = True
        q.save()
        event(o, u, r, "Margin exception approved", text(d, "reason"))
        label = f"Quote v{q.revision} cleared"
        targets["sales"] = label
        public = True
    elif a == "followup":
        o.next_followup = day(d.get("followup"))
        o.sales_note = text(d, "note", 600)
        detail = o.sales_note
    elif a == "accept":
        require(o.quote and str(o.quote.pk) == d.get("quote"))
        accept(o)
        label = "Quote accepted"
        targets.update({team: label for team in o.tasks})
        targets["sales"] = label
        public = True
    elif a == "proof":
        require(
            not o.plain
            and (not o.released or o.hold)
            and not any(x.shipped for x in o.lines.all()),
            "Pause released work first. For shipped work open a service case.",
        )
        p = Proof.objects.create(
            line=l,
            revision=l.proofs.count() + 1,
            spec=text(d, "spec", 600),
            image=clean_image(files.get("proof")),
        )
        label = f"{l.name} proof v{p.revision} issued"
        public = True
    elif a in ["approve", "revise"]:
        p = l.proof
        require(
            p and str(p.pk) == d.get("proof_id") and p.status == "review",
            "This proof is no longer awaiting review.",
        )
        p.status = "approved" if a == "approve" else "changes requested"
        p.feedback = text(d, "feedback", 600, a == "approve")
        if d.get("pin_x") or d.get("pin_y"):
            p.pin_x = number(d.get("pin_x"), 0, 100)
            p.pin_y = number(d.get("pin_y"), 0, 100)
        p.decided_by = u
        p.decided_at = timezone.now()
        p.save()
        label = f"{l.name} v{p.revision} {p.status}"
        targets["art"] = label
        if a == "approve" and o.approved:
            targets["plan"] = "All current proofs approved"
        detail = p.feedback
        public = True
    elif a in ["pay", "refund"]:
        n = amount(d.get("amount"))
        n = n if a == "pay" else -n
        require(
            0 <= o.paid + n <= o.total,
            "Allocation exceeds the balance or received amount.",
        )
        ref = text(d, "reference", 120)
        require(
            not o.payments.filter(reference=ref).exists(),
            "Receipt reference already used.",
        )
        was_cleared = o.cleared
        Payment.objects.create(order=o, reference=ref, amount=n)
        if o.cleared != was_cleared:
            targets["plan"] = (
                "Payment terms met" if o.cleared else "Payment clearance lost"
            )
        if not o.balance and o.delivered:
            targets["care"] = "Balance cleared · check for closure"
        if o.released and not o.cleared:
            o.hold = True
            if was_cleared:
                targets.update(
                    {
                        team: "Work paused · check with planning"
                        for team in ("make", "qc", "ship")
                    }
                )
        label = "Receipt allocated" if n > 0 else "Refund recorded"
        detail = money(n)
        public = True
    elif a == "credit":
        detail = text(d, "reason")
        o.credit = True
        label = "Credit terms authorised"
        targets["plan"] = label
    elif a == "purchase":
        row = next(
            (x for x in requirements(o, True) if str(x["stock"].pk) == d.get("stock")),
            None,
        )
        require(row and row["buy"])
        p = Purchase.objects.create(
            order=o,
            stock=row["stock"],
            supplier=text(d, "supplier", 120),
            eta=day(d.get("eta")),
            qty=number(d.get("qty"), 1, row["buy"]),
            cost=amount(d.get("cost"), True),
        )
        detail = f"PO-{p.pk} · {p.qty} × {p.stock.sku}"
        targets["stock"] = f"PO-{p.pk} · expect {p.qty} units"
    elif a == "withdraw_po":
        p = o.purchases.filter(pk=d.get("purchase")).first()
        require(p and p.outstanding)
        detail = f"PO-{p.pk} · {p.outstanding} cancelled · " + text(d, "reason")
        p.cancelled_qty += p.outstanding
        targets["stock"] = f"PO-{p.pk} · outstanding quantity cancelled"
        p.save()
    elif a == "receive":
        p = o.purchases.filter(pk=d.get("purchase")).first()
        require(p)
        n = number(d.get("qty"), 1, p.outstanding)
        s = Stock.objects.select_for_update().get(pk=p.stock_id)
        move(s, u, o, n, 0, f"Receipt PO-{p.pk}")
        p.received += n
        p.save()
        detail = f"{n} × {s.sku}"
        targets["buy"] = f"PO-{p.pk} · received {n}, {p.outstanding} still due"
    elif a == "reserve":
        reserve(o, u)
        targets["plan"] = "Stock reserved · check release readiness"
    elif a == "plan":
        require(not o.released or o.hold)
        o.slot = text(d, "slot")
        o.promised = day(d.get("promised"))
        o.sample = text(d, "sample", 180)
        detail = o.slot + " · " + o.sample
    elif a == "hold":
        require(o.released and not o.hold)
        targets.update({team: "Work paused" for team in o.tasks})
        o.hold = True
        detail = text(d, "reason")
    elif a == "release":
        require(
            o.ready and (not o.released or o.hold), "Complete all release checks first."
        )
        if not o.released:
            for x in requirements(o, True):
                move(x["stock"], u, o, -x["need"], -x["need"], "Issue to workshop")
        elif not o.plain:
            # Revised specifications require fresh inspection of unshipped work.
            for l in o.lines.all():
                n = l.packable
                l.pending += n
                l.passed -= n
                l.save()
        o.released = True
        o.hold = False
        targets.update({team: "Work released" for team in o.tasks})
        detail = (
            o.slot
            + " · "
            + ", ".join(
                f"{l.pk} proof {l.proof.pk}" if l.proof else f"{l.pk} plain"
                for l in o.lines.all()
            )
        )
    elif a in ["make", "repair"]:
        n = number(d.get("qty"), 1, l.remaining if a == "make" else l.failed)
        if a == "make":
            l.made += n
        else:
            l.failed -= n
        l.pending += n
        l.save()
        detail = f"{l.name} · {n} sent for inspection"
        targets["qc"] = (
            f"{n} for {'reinspection' if a == 'repair' else 'inspection'} · {l.name}"
        )
    elif a == "inspect":
        n = number(d.get("qty"), 1, l.pending)
        f = number(d.get("failed"), 0, n)
        if f:
            l.defect = text(d, "reason", 500)
        l.pending -= n
        l.failed += f
        l.passed += n - f
        if f:
            targets["make"] = f"{f} returned for rework · {l.name}"
        if n > f:
            targets["ship"] = f"{n-f} passed · ready to pack · {l.name}"
        l.save()
        detail = f"{l.name} · {n-f} passed, {f} returned. " + (l.defect if f else "")
    elif a == "ship":
        n = number(d.get("qty"), 1, l.packable)
        if "packed" in d:
            require(
                number(d.get("packed")) == n,
                "Pack count must match the dispatch quantity.",
            )
        tracking = text(d, "tracking")
        require(
            not l.shipments.filter(tracking=tracking).exists(),
            "Duplicate tracking for this line.",
        )
        Shipment.objects.create(line=l, qty=n, tracking=tracking)
        targets["care"] = f"{n} dispatched · confirm delivery · {l.name}"
        detail = f"{n} × {l.name} · {tracking}"
        public = True
    elif a == "deliver":
        s = Shipment.objects.filter(
            line__order=o, pk=d.get("shipment"), received=False
        ).first()
        require(s)
        s.received = True
        s.evidence = text(d, "evidence")
        s.save()
        label = "Delivery confirmed"
        if o.delivered and o.balance:
            targets["finance"] = "Delivery complete · check outstanding balance"
        detail = s.tracking
        public = True
    elif a in ["case", "report"]:
        require(not o.issue)
        o.issue = text(d, "issue", 800)
        if d.get("resolution_type") in ("Replacement", "Repair", "Missing items"):
            o.issue = d["resolution_type"] + " requested · " + o.issue
        label = "Service case opened"
        targets.update({team: label for team in ("sales", "care", "qc")})
        detail = o.issue
        public = True
    elif a == "resolve":
        require(o.issue)
        targets["sales"] = "Service case resolved"
        detail = text(d, "resolution", 800)
        o.issue = ""
        public = True
    elif a == "close":
        require(
            o.delivered
            and not o.balance
            and not o.issue
            and not o.hold
            and not any(p.outstanding for p in o.purchases.all()),
            "Clear deliveries, purchase receipts, balance, holds and service cases first.",
        )
        o.closed = True
        targets["sales"] = "Project closed"
        public = True
    elif a == "cancel":
        require(
            not o.released
            and not o.paid
            and not any(p.outstanding for p in o.purchases.all()),
            "Resolve payments and open purchases before cancelling unreleased work.",
        )
        if o.reserved:
            for x in requirements(o, True):
                move(x["stock"], u, o, 0, -x["need"], "Cancellation")
            o.reserved = False
        targets.update({team: "Order cancelled" for team in o.tasks})
        o.cancelled = True
        detail = text(d, "reason")
        public = True
    o.version += 1
    o.save()
    handoff(event(o, u, r, label, detail, public), targets, a)
    return o
