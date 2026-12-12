"""Read-only department answers computed from the same seller and filters as the board."""

from collections import Counter, defaultdict
from datetime import timedelta
import re

from .atelier import CAPACITY
from .models import money, ROLES


def guidance(brand, role, rows, today, stocks=()):
    active = [r["o"] for r in rows if r["active"]]
    orders = [r["o"] for r in rows if not r["o"].cancelled]
    confirmed = [o for o in orders if o.accepted]
    horizon = today + timedelta(days=7)
    groups = []

    def answer(title, rule, entries):
        entries = list(entries)
        groups.append(
            dict(title=title, rule=rule, count=len(entries), rows=entries[:12])
        )

    def due(o):
        return o.promised or o.deadline

    def label(o):
        return f"{o.company} · {o.ref}"

    def link(o, anchor=""):
        return f"/order/{o.pk}/?role={role}" + anchor

    def reason(o):
        if o.hold:
            return "On hold"
        if not o.accepted:
            return o.status
        waiting = [name for name, done, _ in o.checks if not done]
        return "Waiting on " + ", ".join(waiting) if waiting else o.status

    if role == "sales":
        ranked = []
        for o in active:
            if o.accepted:
                continue
            rating = (
                (40 if o.followup_lane == "priority" else 0)
                + (30 if o.next_followup and o.next_followup <= today else 0)
                + (20 if due(o) <= horizon else 0)
                + (10 if o.quote else 0)
            )
            ranked.append((rating, o))
        ranked.sort(key=lambda item: (-item[0], due(item[1])))
        quoted = [o for o in orders if o.quote]
        accepted = sum(o.accepted for o in quoted)
        conversion = (
            f"{accepted} of {len(quoted)} quoted projects accepted"
            if quoted
            else "No issued quotes"
        )
        answer(
            "Who needs a follow-up?",
            conversion
            + ". Priority adds 40, follow-up due 30, due within a week 20 and an existing quote 10.",
            (
                (
                    label(o),
                    f"{score}/100 · {o.status} · {due(o):%d %b}",
                    link(o, "#followup"),
                )
                for score, o in ranked
            ),
        )

    if role in ("finance", "manager"):
        answer(
            "Which balances are open?",
            "Accepted orders, largest balance first. A delivery date is not a payment due date.",
            (
                (
                    label(o),
                    money(o.balance)
                    + (" · Delivered" if o.delivered else " · " + o.status),
                    link(o),
                )
                for o in sorted(confirmed, key=lambda o: -o.balance)
                if o.balance > 0
            ),
        )
        costed = [o for o in confirmed if o.quote and o.quote.cost]
        profits = Counter()
        for o in costed:
            revenue = o.total - o.quote.snapshot.get("extras", {}).get("tax", 0)
            profits[o.company] += revenue - o.quote.cost
        answer(
            "Where is gross profit highest?",
            "Accepted quotes with recorded cost. Excludes tax. Costs are job-level estimates.",
            ((name, money(value), None) for name, value in profits.most_common()),
        )

    if role in ("stock", "buy"):
        onhand = {s.sku: s.available for s in stocks}
        demand = Counter()
        inbound = Counter()
        vendors = defaultdict(Counter)
        for o in orders:
            required = (
                o.accepted
                and not o.reserved
                and not o.released
                and not o.closed
                and due(o) <= horizon
            )
            if required:
                for line in o.lines.all():
                    demand.update(line.needs)
            for po in o.purchases.all():
                vendor = vendors[po.supplier]
                vendor["ordered"] += po.qty - po.cancelled_qty
                vendor["received"] += po.received
                if po.eta < today:
                    vendor["late"] += po.outstanding
                if required and po.eta <= due(o):
                    inbound[po.stock.sku] += po.outstanding
        gaps = Counter(
            {sku: n - onhand.get(sku, 0) - inbound[sku] for sku, n in demand.items()}
        )
        answer(
            "Which materials are short?",
            "Unreserved accepted work due in seven days or earlier, less free stock and incoming units expected by each due date. Verify overdue receipts.",
            (
                (
                    sku,
                    f"{gap} short · {demand[sku]} needed · {onhand.get(sku,0)} free · {inbound[sku]} inbound",
                    None,
                )
                for sku, gap in gaps.most_common()
                if gap > 0
            ),
        )
        if role == "buy":
            answer(
                "Which suppliers have late receipts?",
                "Units outstanding after their purchase ETA. Received quantities include partial deliveries.",
                (
                    (
                        name,
                        f"{data['late']} overdue · {data['received']} / {data['ordered']} received",
                        None,
                    )
                    for name, data in sorted(
                        vendors.items(), key=lambda pair: -pair[1]["late"]
                    )
                    if data["late"]
                ),
            )
        else:
            locations = defaultdict(Counter)
            for s in stocks:
                locations[s.location]["available"] += s.available
                locations[s.location]["low"] += s.available <= 5
            answer(
                "Where is stock low?",
                "Warehouse locations with variants at five or fewer available units.",
                (
                    (
                        name,
                        f"{data['low']} low variants · {data['available']} free units",
                        "#stock-list",
                    )
                    for name, data in sorted(locations.items())
                    if data["low"]
                ),
            )

    if role in ("qc", "make", "manager"):
        defects = [(o, l) for o in active for l in o.lines.all() if l.failed]
        answer(
            "Which batches need rework?",
            "Current failed units by line, with the latest recorded defect.",
            (
                (
                    label(o),
                    f"{l.failed} × {l.name} · {l.defect}",
                    link(o, f"#line-{l.pk}"),
                )
                for o, l in sorted(defects, key=lambda pair: -pair[1].failed)
            ),
        )
        by_product = Counter()
        for _, l in defects:
            by_product[l.name] += l.failed
        answer(
            "Which products have open defects?",
            "Open units only. Corrected units drop out of this breakdown.",
            (
                (name, f"{count} units", None)
                for name, count in by_product.most_common()
            ),
        )

    if role == "art":
        answer(
            "Which designs need edits?",
            "Latest buyer decision on each design. Open the line for reference photos and pins.",
            (
                (label(o), l.proof.feedback, link(o, f"#line-{l.pk}"))
                for o in active
                for l in o.lines.all()
                if l.proof and l.proof.status == "changes requested"
            ),
        )

    if role == "care":
        answer(
            "Who needs a service update?",
            "Open complaints first, then deliveries awaiting confirmation.",
            (
                (label(o), o.issue or "Awaiting proof of delivery", link(o, "#service"))
                for o in sorted(active, key=lambda o: (not o.issue, due(o)))
                if o.issue or any(l.shipped > l.delivered for l in o.lines.all())
            ),
        )
    if role == "ship":
        drops = []
        for o in active:
            ready = sum(l.packable for l in o.lines.all())
            if not o.released or o.hold or not ready:
                continue
            postcode = re.search(r"\b\d{5}\b", o.address)
            zone = postcode.group() if postcode else "Check address"
            drops.append((zone, label(o), f"{zone} · {ready} ready", link(o)))
        answer(
            "Which stops can travel together?",
            "Ready-to-pack orders sorted by postcode. Confirm routes with the courier.",
            ((name, detail, url) for _, name, detail, url in sorted(drops)),
        )

    risk = [o for o in active if not o.delivered and (o.hold or due(o) <= horizon)]
    answer(
        "Which orders are at risk?",
        "Open orders on hold, overdue or due in the next seven days. Uses the promised date when available.",
        (
            (label(o), f"{due(o):%d %b} · {reason(o)}", link(o))
            for o in sorted(risk, key=due)
        ),
    )
    answer(
        "Who takes the next step?",
        "Teams with outstanding tasks. Buyer approvals may still be pending.",
        (
            (
                label(o),
                ", ".join(ROLES.get(r, r) for r in o.tasks) or "Review order",
                link(o),
            )
            for o in active
        ),
    )

    return dict(
        advice=groups,
        daily_units=CAPACITY[brand.pk],
        workload=sum(
            l.remaining + l.failed for o in active if o.accepted for l in o.lines.all()
        ),
        capacity_tool=role in ("manager", "plan", "make"),
    )
