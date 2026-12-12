"""Read-only department views. Use the same seller-scoped records as the work list."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import timedelta

from django.utils import timezone

from .models import ROLES, money


def percent(n, total):
    return min(100, 100 * n // total) if total else 0


@dataclass
class Segment:
    key: str
    label: str
    color: str
    value: int = 0
    members: set = field(default_factory=set)
    items: list = field(default_factory=list)

    @property
    def count(self):
        return len(self.members)


class Board:
    """Chart values can count units, sen or lines. Drill-down counts distinct records."""

    def __init__(self, title, scope, kind, highlights, empty, segments, unit="projects"):
        self.title = title
        self.scope = scope
        self.kind = kind
        self.highlights = highlights
        self.empty = empty
        self.unit = unit
        self.segments = {key: Segment(key, label, color) for key, label, color in segments}
        self.overview = Segment("", highlights, "sky")
        self.shortcuts = {}
        self.notes = []
        self.focus = ""

    def add(self, key, obj, value=1):
        if value > 0:
            group = self.segments[key]
            group.value += value
            group.members.add(obj.pk)
            self.overview.members.add(obj.pk)

    def shortcut(self, key, label, objects):
        # Queue filters may overlap. Keep them out of the chart denominator.
        self.shortcuts[key] = Segment(key, label, "sky", members={o.pk for o in objects})

    def preview(self, obj, title, detail, badge, url, rank=0, image="", keys=None):
        item = dict(title=title, detail=detail, badge=badge, url=url, rank=rank, image=image)
        self.overview.items.append(item)
        for segment in self.segments.values():
            if obj.pk in segment.members and (keys is None or segment.key in keys):
                segment.items.append(item)

    def finish(self, focus):
        self.total = sum(group.value for group in self.segments.values())
        self.headline = money(self.total) if self.unit == "RM" else f"{self.total:,} {self.unit}"
        if hasattr(self, "ratio"):
            self.rate = percent(self.ratio[1], self.total) if self.total else None
        self.focus = focus if focus in self.segments else ""
        self.selected = self.segments.get(focus) or self.shortcuts.get(focus)
        self.filter_key = self.selected.key if self.selected else ""
        self.panels = [self.overview, *self.segments.values()]
        start = 0
        maximum = max(s.value for s in self.segments.values())
        for group in self.panels:
            group.items = sorted(group.items, key=lambda item: item["rank"])[:3]
            group.display = money(group.value) if self.unit == "RM" else f"{group.value:,}"
            previous = round(1000 * start / (self.total or 1))
            group.start = round(100 * start / (self.total or 1), 4)
            group.offset = -group.start
            group.share = round(100 * group.value / (self.total or 1), 4)
            group.scale = round(100 * group.value / (maximum or 1), 4)
            start += group.value
            # Round cumulative boundaries so displayed shares still sum to 100%.
            group.percent = (round(1000 * start / (self.total or 1)) - previous) / 10
        return self

    def matches(self, obj):
        return not self.selected or obj.pk in self.selected.members


def progress(row, label, complete, total, action="", target=""):
    row.update(
        progress=label,
        pct=percent(complete, total) if total else None,
        action=action,
        target=target,
    )


def task(board, row, role, detail, action, rank=0, target="", image="", keys=None):
    order = row["o"]
    url = f"/order/{order.pk}/?role={role}" + (f"#{target}" if target else "")
    board.preview(order, order.company, detail, action, url, rank, image, keys)


def sales(rows, today):
    b = Board(
        "Quotation pipeline",
        "Open projects by latest quotation",
        "bars",
        "Sales priorities",
        "New enquiries will appear here for quotation.",
        [
            ("new", "To quote", "sky"),
            ("review", "Margin review", "violet"),
            ("expired", "Expired", "coral"),
            ("waiting", "With buyer", "gold"),
            ("won", "Accepted", "mint"),
        ],
    )
    followups = unassigned = 0
    for row in rows:
        o = row["o"]
        q = o.quote
        due = o.next_followup and o.next_followup <= today
        followups += int(bool(due))
        unassigned += int(not o.owner_id)
        if o.accepted:
            key, rank, action = "won", 5, "Handoff"
        elif not q:
            key, rank, action = "new", 1, "Quote"
        elif not q.reviewed:
            key, rank, action = "review", 3, "Check review"
        elif q.expiry < today:
            key, rank, action = "expired", 0, "Requote"
        else:
            key, rank, action = "waiting", 2, "Follow up"
        b.add(key, o)
        label = (
            f"v{q.revision} · {money(q.amount)}"
            if q
            else f"{sum(l.qty for l in o.lines.all())} units requested"
        )
        if q and not o.accepted:
            label += f" · Valid to {q.expiry:%d %b}"
        target = "quotation" if key in ("new", "expired") else ""
        if due:
            rank, action, target = -1, "Contact due", "followup"
            label = f"Follow up {o.next_followup:%d %b} · {label}"
        progress(
            row,
            label,
            int(bool(q)) + int(bool(q and q.reviewed)) + int(o.accepted),
            3,
            action,
            target,
        )
        task(b, row, "sales", label, action, rank, target)
    b.notes = [f"{followups} follow-ups due", f"{unassigned} unassigned"]
    orders = [r["o"] for r in rows]
    b.shortcut(
        "followups",
        "Follow-ups due",
        (o for o in orders if o.next_followup and o.next_followup <= today),
    )
    b.shortcut("unassigned", "Unassigned", (o for o in orders if not o.owner_id))
    b.shortcut(
        "expiring",
        "Expires within 7 days",
        (
            o
            for o in orders
            if not o.accepted
            and o.quote
            and o.quote.reviewed
            and today <= o.quote.expiry <= today + timedelta(days=7)
        ),
    )
    return b


def artwork(rows):
    b = Board(
        "Proof approvals",
        "Latest proof per custom line · Open confirmed orders",
        "ring",
        "Design worklist",
        "Accepted custom orders will appear here for proofing.",
        [
            ("changes", "Revise", "coral"),
            ("missing", "First proof", "sky"),
            ("review", "With buyer", "gold"),
            ("approved", "Approved", "mint"),
        ],
        "lines",
    )
    for row in rows:
        o = row["o"]
        if not o.accepted or o.plain:
            continue
        lines = list(o.lines.all())
        done = 0
        for line in lines:
            proof = line.proof
            key = (
                {"approved": "approved", "changes requested": "changes"}.get(proof.status, "review")
                if proof
                else "missing"
            )
            b.add(key, o)
            done += int(key == "approved")
            detail = line.name + (f" · v{proof.revision}" if proof else " · Awaiting design")
            if key == "changes":
                detail += " · " + proof.feedback[:90]
            task(
                b,
                row,
                "art",
                detail,
                b.segments[key].label,
                list(b.segments).index(key),
                f"line-{line.pk}",
                f"/file/{o.pk}/proof/{proof.pk}/" if proof else "",
                [key],
            )
        progress(row, f"{done} of {len(lines)} lines approved", done, len(lines), "Proofs")
    todo = b.segments["missing"].members | b.segments["changes"].members
    b.shortcut("designtodo", "Needs design", (r["o"] for r in rows if r["o"].pk in todo))
    b.shortcut(
        "signoff",
        "All lines approved",
        (r["o"] for r in rows if r["o"].accepted and not r["o"].plain and r["o"].approved),
    )
    b.ratio = ("Approved", b.segments["approved"].value)
    return b


def finance(rows):
    b = Board(
        "Payment collection",
        "Accepted orders including closed · Net of refunds",
        "ring",
        "Collection priorities",
        "Accepted quotations will populate the ledger.",
        [
            ("deposit", "Deposit gap", "coral"),
            ("balance", "Other balance", "gold"),
            ("received", "Collected", "mint"),
        ],
        "RM",
    )
    for row in rows:
        o = row["o"]
        if not o.accepted or o.cancelled:
            continue
        deposit = 0 if o.credit else max(0, o.quote.deposit - o.paid)
        b.add("deposit", o, deposit)
        b.add("balance", o, o.balance - deposit)
        b.add("received", o, o.paid)
        label = f"{money(o.paid)} of {money(o.total)} paid"
        detail = (
            f"{money(deposit)} to clear deposit"
            if deposit
            else f"{money(o.balance)} outstanding" if o.balance else label
        )
        if o.credit:
            detail += " · Credit"
        progress(row, label, o.paid, o.total, "Ledger", "ledger")
        task(
            b,
            row,
            "finance",
            detail,
            "Deposit" if deposit else "Balance" if o.balance else "Paid",
            0 if deposit else 1 if o.balance else 2,
            "ledger",
            keys=[],
        )
        for key, amount in (
            ("deposit", deposit),
            ("balance", o.balance - deposit),
            ("received", o.paid),
        ):
            if amount:
                b.segments[key].items.append(
                    dict(
                        title=o.company,
                        detail=label,
                        badge=money(amount),
                        url=f"/order/{o.pk}/?role=finance#ledger",
                        rank=0,
                    )
                )
    orders = [r["o"] for r in rows if r["active"] and r["o"].accepted]
    b.shortcut("credit", "On credit", (o for o in orders if o.credit))
    b.shortcut("unpaid", "Balance outstanding", (o for o in orders if o.balance))
    b.shortcut("settled", "Fully paid", (o for o in orders if not o.balance))
    b.ratio = ("Collected", b.segments["received"].value)
    return b


def materials(rows, stocks, today, role):
    # Match workflow.requirements per order, without creating stock on a dashboard GET.
    available = {s.sku: s.available for s in stocks}
    if role == "buy":
        b = Board(
            "Sourcing needs",
            "Open projects · Shortages and purchase quantities",
            "bars",
            "Sourcing priorities",
            "No purchase orders or uncovered shortages.",
            [
                ("source", "To source", "sky"),
                ("latepo", "Past ETA", "coral"),
                ("incoming", "On order", "gold"),
                ("received", "Received", "mint"),
            ],
            "units",
        )
    else:
        b = Board(
            "Material allocation",
            "Confirmed projects before workshop release",
            "strip",
            "Warehouse priorities",
            "No projects are waiting for material allocation.",
            [
                ("short", "Short stock", "coral"),
                ("ready", "Can reserve", "sky"),
                ("reserved", "Reserved", "mint"),
            ],
        )
    uncovered = waiting = 0
    for row in rows:
        o = row["o"]
        if not o.accepted:
            continue
        incoming = Counter()
        for po in o.purchases.all():
            key = "latepo" if po.eta < today else "incoming"
            if role == "buy":
                b.add(key, o, po.outstanding)
                b.add("received", o, po.received)
            if po.outstanding:
                waiting += po.outstanding
                incoming[po.stock.sku] += po.outstanding
                task(
                    b,
                    row,
                    role,
                    f"PO-{po.pk} · {po.supplier} · {po.outstanding} due {po.eta:%d %b}",
                    ("Receive" if role == "stock" else "Past ETA" if key == "latepo" else "Track PO"),
                    0 if key == "latepo" else 2,
                    "materials",
                    keys=[key],
                )
            if role == "buy" and po.received:
                task(
                    b,
                    row,
                    role,
                    f"PO-{po.pk} · {po.supplier} · {po.received} received",
                    "Receipt",
                    5,
                    "materials",
                    keys=["received"],
                )
        if o.released:
            progress(row, "Issued to workshop", 1, 1, "Materials", "materials")
            continue
        needs = Counter()
        for line in o.lines.all():
            needs.update(line.needs)
        short = {
            sku: n - available.get(sku, 0)
            for sku, n in needs.items()
            if not o.reserved and n > available.get(sku, 0)
        }
        total, gap = sum(needs.values()), sum(short.values())
        if role == "buy":
            to_buy = {sku: n - incoming[sku] for sku, n in short.items() if n > incoming[sku]}
            b.add("source", o, sum(to_buy.values()))
            for sku, n in to_buy.items():
                task(
                    b,
                    row,
                    role,
                    f"{sku} · {n} still needed",
                    "Source",
                    1,
                    "materials",
                    keys=["source"],
                )
            uncovered += int(bool(to_buy))
            label = f"{sum(to_buy.values())} to buy · {sum(incoming.values())} inbound"
            progress(
                row,
                label,
                total - sum(to_buy.values()),
                total,
                "Materials",
                "materials",
            )
        else:
            key = "reserved" if o.reserved else "short" if gap else "ready"
            b.add(key, o)
            detail = f"{total} units · {len(needs)} variants"
            if gap:
                sku = next(iter(short))
                detail = f"{gap} short · {sku}" + (f" + {len(short)-1} more" if len(short) > 1 else "")
            task(
                b,
                row,
                role,
                detail,
                b.segments[key].label,
                1 if key == "ready" else 3 if gap else 4,
                "materials",
            )
            progress(
                row,
                (f"{total-gap} / {total} available" if not o.reserved else f"{total} reserved"),
                total - gap,
                total,
                "Stock",
                "materials",
            )
    orders = [r["o"] for r in rows if r["o"].accepted]
    b.shortcut(
        "receipts",
        "Awaiting receipts",
        (o for o in orders if any(p.outstanding for p in o.purchases.all())),
    )
    b.shortcut(
        "partialpo",
        "Partial receipts",
        (o for o in orders if any(p.received and p.outstanding for p in o.purchases.all())),
    )
    if role == "buy":
        b.notes = [f"Projects to source · {uncovered}", "Stock checked per project"]
    else:
        b.notes = [f"{waiting} inbound units", "Free stock checked per project"]
    return b


def planning(rows):
    b = Board(
        "Release readiness",
        "Open confirmed projects · Workshop schedule",
        "bars",
        "Release checklist",
        "Accepted projects will appear here for scheduling.",
        [
            ("hold", "On hold", "coral"),
            ("blocked", "Checks pending", "gold"),
            ("ready", "Ready to release", "sky"),
            ("released", "Released", "mint"),
        ],
    )
    for row in rows:
        o = row["o"]
        if not o.accepted:
            continue
        key = "hold" if o.hold else "released" if o.released else "ready" if o.ready else "blocked"
        b.add(key, o)
        gaps = [ROLES[team] for _, ok, team in o.checks if not ok]
        complete = len(o.checks) - len(gaps)
        text = f"{complete}/5 checks · " + (", ".join(gaps) if gaps else o.slot)
        progress(row, text, complete, 5, "Schedule", "schedule")
        row["checks"] = o.checks
        task(
            b,
            row,
            "plan",
            text,
            (
                "Review hold"
                if o.hold
                else "Release" if key == "ready" else "Schedule" if gaps else "Booked"
            ),
            {"hold": 0, "ready": 1, "blocked": 2, "released": 3}[key],
            "schedule",
        )
    pending = [r["o"] for r in rows if r["o"].accepted and (not r["o"].released or r["o"].hold)]
    for key, label in (
        ("art", "Needs artwork"),
        ("finance", "Payment terms"),
        ("stock", "Missing stock"),
        ("plan", "Schedule needed"),
    ):
        b.shortcut(
            "gate-" + key,
            label,
            (o for o in pending if any(not ok and team == key for _, ok, team in o.checks)),
        )
    return b


def workshop(rows, role):
    if role == "make":
        b = Board(
            "Workshop output",
            "Units on released jobs · Paused work excluded",
            "ring",
            "Workstation priorities",
            "Planning has no active releases for the workshop.",
            [
                ("remaining", "To make", "sky"),
                ("failed", "Rework", "coral"),
                ("pending", "Awaiting QC", "gold"),
                ("passed", "Passed", "mint"),
            ],
            "units",
        )
    elif role == "qc":
        b = Board(
            "Inspection results",
            "Made units on active releases · Latest outcome",
            "strip",
            "Inspection bench",
            "No completed units on active releases yet.",
            [
                ("pending", "To inspect", "gold"),
                ("failed", "Returned", "coral"),
                ("passed", "Passed", "mint"),
            ],
            "units",
        )
    else:
        b = Board(
            "Fulfilment",
            "Units on active releases · Paused work excluded",
            "columns",
            "Packing & tracking",
            "No released lines to dispatch or track.",
            [
                ("waiting", "Upstream", "violet"),
                ("packable", "To pack", "sky"),
                ("transit", "In transit", "gold"),
                ("delivered", "Delivered", "mint"),
            ],
            "units",
        )
    for row in rows:
        o = row["o"]
        if not o.released or o.hold:
            continue
        lines = list(o.lines.all())
        qty = sum(l.qty for l in lines)
        made = sum(l.made for l in lines)
        if role == "make":
            progress(
                row,
                f"{made} / {qty} made · {sum(l.failed for l in lines)} rework",
                made,
                qty,
                "Workshop",
            )
        elif role == "qc":
            passed = sum(l.passed for l in lines)
            progress(
                row,
                (f"{passed} / {made} made units passed" if made else "Waiting for production"),
                passed,
                made,
                "Inspect" if any(l.pending for l in lines) else "Results",
            )
        else:
            shipped = sum(l.shipped for l in lines)
            progress(
                row,
                f"{shipped} / {qty} dispatched",
                shipped,
                qty,
                "Dispatch" if any(l.packable for l in lines) else "Details",
            )
        for line in lines:
            values = dict(
                remaining=line.remaining,
                failed=line.failed,
                pending=line.pending,
                passed=line.passed,
                waiting=line.qty - line.passed,
                packable=line.packable,
                transit=line.shipped - line.delivered,
                delivered=line.delivered,
            )
            for rank, (key, segment) in enumerate(b.segments.items()):
                n = values[key]
                if not n:
                    continue
                b.add(key, o, n)
                detail = f"{n} × {line.name}"
                if key == "failed":
                    detail += " · " + line.defect[:80]
                elif key in ("transit", "delivered"):
                    detail += (
                        " · "
                        + ", ".join(
                            s.tracking
                            for s in line.shipments.all()
                            if s.received == (key == "delivered")
                        )[:80]
                    )
                elif role == "make" and o.slot:
                    detail += " · " + o.slot
                priority = rank
                if role == "ship":
                    priority = {
                        "packable": 0,
                        "transit": 1,
                        "waiting": 2,
                        "delivered": 3,
                    }[key]
                task(
                    b,
                    row,
                    role,
                    detail,
                    segment.label,
                    priority,
                    f"line-{line.pk}",
                    keys=[key],
                )
    b.shortcut("paused", "Paused jobs", (r["o"] for r in rows if r["o"].hold))
    if role == "qc":
        b.shortcut("cases", "Service cases", (r["o"] for r in rows if r["o"].issue))
        b.shortcuts["pending"] = b.segments["pending"]
        b.shortcuts["failed"] = b.segments["failed"]
    elif role == "ship":
        b.shortcuts["packable"] = b.segments["packable"]
        b.shortcut(
            "partial", "Part dispatched", (r["o"] for r in rows if r["status"] == "Part dispatched")
        )
    if role == "make":
        b.shortcuts["remaining"] = b.segments["remaining"]
        b.shortcuts["failed"] = b.segments["failed"]
        b.ratio = (
            "Made",
            sum(s.value for k, s in b.segments.items() if k != "remaining"),
        )
    return b


def care(rows):
    b = Board(
        "After-sales service",
        "Open confirmed projects · Cases take priority",
        "bars",
        "Customer follow-up",
        "No open confirmed orders to follow up.",
        [
            ("case", "Open case", "coral"),
            ("transit", "In transit", "sky"),
            ("blocked", "Closure blocked", "gold"),
            ("ready", "Ready to close", "mint"),
            ("waiting", "Awaiting dispatch", "violet"),
        ],
    )
    for row in rows:
        o = row["o"]
        if not o.accepted:
            continue
        lines = list(o.lines.all())
        qty, delivered = sum(l.qty for l in lines), sum(l.delivered for l in lines)
        transit = [s for l in lines for s in l.shipments.all() if not s.received]
        if o.issue:
            key, detail, action = "case", o.issue[:100], "Resolve"
        elif transit:
            key, detail, action = (
                "transit",
                f"{len(transit)} pending · {transit[0].tracking}",
                "Confirm",
            )
        elif o.delivered:
            blockers = [
                label
                for label, blocked in (
                    ("Balance", o.balance),
                    ("Hold", o.hold),
                    ("Open PO", any(p.outstanding for p in o.purchases.all())),
                )
                if blocked
            ]
            key = "blocked" if blockers else "ready"
            detail, action = " · ".join(blockers) or "Delivery and settlement complete", (
                "Review" if blockers else "Close"
            )
        else:
            key, detail, action = "waiting", row["status"], "Track"
        target = f"line-{transit[0].line_id}" if key == "transit" else "service"
        b.add(key, o)
        progress(
            row,
            f"{delivered} / {qty} delivered · {b.segments[key].label}",
            delivered,
            qty,
            action,
            target,
        )
        task(b, row, "care", detail, action, list(b.segments).index(key), target)
    b.shortcut(
        "evidence",
        "Needs delivery evidence",
        (r["o"] for r in rows if any(l.shipped > l.delivered for l in r["o"].lines.all())),
    )
    b.shortcuts["case"] = b.segments["case"]
    b.shortcuts["ready"] = b.segments["ready"]
    return b


def management(rows):
    b = Board(
        "Delivery outlook",
        "Open projects by confirmed or requested date",
        "columns",
        "Management priorities",
        "No open projects for this seller.",
        [
            ("overdue", "Overdue", "coral"),
            ("week", "Next 7 days", "gold"),
            ("later", "Later", "sky"),
        ],
    )
    reviews = holds = 0
    for row in rows:
        o = row["o"]
        key = "overdue" if row["late"] else "week" if row["near"] else "later"
        b.add(key, o)
        review = bool(o.quote and not o.quote.reviewed)
        reviews += review
        holds += o.hold
        label = f"{row['due']:%d %b} · {row['status']}"
        action = (
            "Margin review"
            if review
            else "On hold" if o.hold else "Case" if o.issue else b.segments[key].label
        )
        task(
            b,
            row,
            "manager",
            label,
            action,
            0 if review else 1 if o.issue or o.hold else 2,
            "exception" if review else "",
        )
        lines = list(o.lines.all())
        n, qty = sum(l.delivered for l in lines), sum(l.qty for l in lines)
        progress(
            row,
            f"{n} / {qty} delivered",
            n,
            qty,
            "Review" if review else "Open",
            "exception" if review else "",
        )
    b.notes = [f"{reviews} margin reviews", f"{holds} on hold"]
    b.shortcut(
        "approvals",
        "Margin reviews",
        (r["o"] for r in rows if r["o"].quote and not r["o"].quote.reviewed),
    )
    b.shortcut("holds", "On hold", (r["o"] for r in rows if r["o"].hold))
    b.shortcut("cases", "Service cases", (r["o"] for r in rows if r["o"].issue))
    return b


def catalogue(products):
    b = Board(
        "Listing readiness",
        "Image, guide, lead time and use cases · All listings",
        "ring",
        "Listing checklist",
        "Add a product to start the catalogue.",
        [
            ("incomplete", "Published with gaps", "gold"),
            ("complete", "Published & complete", "mint"),
            ("hidden", "Hidden", "violet"),
        ],
        "products",
    )
    for p in products:
        fields = (
            ("image", p.photo or p.image != "placeholder"),
            ("guide", p.size_guide),
            ("lead time", p.lead_time),
            ("use cases", p.collections),
        )
        gaps = [name for name, value in fields if not value]
        p.checklist = "Add " + ", ".join(gaps) if gaps else "All four details present"
        p.coverage = (4 - len(gaps)) * 25
        key = "hidden" if not p.active else "incomplete" if gaps else "complete"
        b.add(key, p)
        b.preview(
            p,
            p.name,
            p.checklist,
            f"{4-len(gaps)}/4",
            f"/catalog/{p.brand_id}/{p.pk}/",
            0 if key == "incomplete" else 1 if gaps else 2,
            p.picture,
        )
    b.ratio = ("Published", sum(p.active for p in products))
    return b


def audit(events, today):
    dates = [today - timedelta(days=n) for n in range(6, -1, -1)]
    b = Board(
        "Activity by day",
        "Last 7 days within the latest 100 events · MYT",
        "calendar",
        "Latest changes",
        "No changes recorded in the past week.",
        [(d.isoformat(), d.strftime("%a"), "mint" if d == today else "sky") for d in dates],
        "events",
    )
    for event in events:
        local = timezone.localtime(event.created)
        key = local.date().isoformat()
        if key in b.segments:
            b.add(key, event)
            url = (
                f"/order/{event.order_id}/?role=audit"
                if event.order_id
                else f"?focus={key}#event-{event.pk}"
            )
            b.preview(
                event,
                event.action,
                f"{event.actor} · {local:%d %b, %H:%M}",
                ROLES.get(event.role, event.role.title()),
                url,
            )
    return b


def order_board(role, rows, today, stocks):
    active = sorted((r for r in rows if r["active"]), key=lambda r: r["due"])
    if role == "sales":
        return sales(active, today)
    if role == "art":
        return artwork(active)
    if role == "finance":
        return finance(rows)
    if role in ("buy", "stock"):
        return materials(active, stocks, today, role)
    if role == "plan":
        return planning(active)
    if role in ("make", "qc", "ship"):
        return workshop(active, role)
    if role == "care":
        return care(active)
    if role == "manager":
        return management(active)
    raise ValueError("Unknown department")
