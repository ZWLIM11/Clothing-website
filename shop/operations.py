"""Seller-scoped supplementary tools. The workflow still owns all order transitions."""

from collections import defaultdict
from datetime import timedelta
from io import BytesIO
import qrcode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .atelier import CAPACITY
from .models import Event, Order, WorkshopPhoto, Line
from .workflow import clean_image, event, text, require, roles, handoff
from .views import scope

LANES = {
    "inbox": "New lead",
    "contacted": "Contacted",
    "waiting": "Waiting on client",
    "priority": "Priority",
}
PHOTO_TEAMS = {"make", "qc", "manager", "care", "plan"}
LABEL_TEAMS = {"stock", "make", "plan", "qc", "ship"}


def checkpoints(lines):
    total = sum(l.qty for l in lines)
    if not total:
        return []
    return [
        (name, count, total, round(100 * count / total))
        for name, count in (
            ("Made", sum(l.made for l in lines)),
            ("QC passed", sum(l.passed for l in lines)),
            ("Dispatched", sum(l.shipped for l in lines)),
            ("Delivered", sum(l.delivered for l in lines)),
        )
    ]


def workbench(brand, role, rows, today):
    if role == "stock":
        return dict(low=[s for s in rows if s.available <= 5])
    active = [r["o"] for r in rows if r["active"]]
    if role == "sales":
        leads = [o for o in active if not o.accepted]
        for o in leads:
            o.due_call = o.next_followup and o.next_followup <= today
        return dict(
            lanes=LANES,
            pipeline=[
                (
                    key,
                    label,
                    sorted(
                        [o for o in leads if o.followup_lane == key],
                        key=lambda o: (not o.due_call, o.deadline),
                    ),
                )
                for key, label in LANES.items()
            ],
            due_calls=sum(bool(o.due_call) for o in leads),
        )
    if role == "plan":
        capacity = CAPACITY[brand.pk]
        grid = []
        for i in range(14):
            date = today + timedelta(days=i)
            jobs = [o for o in active if o.accepted and o.promised == date]
            count = sum(l.remaining for o in jobs for l in o.lines.all())
            grid.append((date, jobs, count, count > capacity))
        return dict(
            calendar=grid,
            capacity=capacity,
            unscheduled=[o for o in active if o.accepted and not o.promised],
        )
    if role == "buy":
        vendors = defaultdict(dict)
        for row in rows:
            for purchase in row["o"].purchases.all():
                if purchase.cancelled_qty == purchase.qty:
                    continue
                key = purchase.stock.sku
                if (
                    purchase.supplier not in vendors[key]
                    or purchase.pk > vendors[key][purchase.supplier].pk
                ):
                    vendors[key][purchase.supplier] = purchase
        for records in vendors.values():
            for po in records.values():
                po.unit_cost = (po.cost + po.qty // 2) // po.qty
        return dict(
            vendors=[
                (sku, sorted(records.values(), key=lambda p: p.unit_cost))
                for sku, records in sorted(vendors.items())
            ]
        )
    if role in {"finance", "manager"}:
        confirmed = [r["o"] for r in rows if r["o"].accepted and not r["o"].cancelled]
        costed = [o for o in confirmed if o.quote and o.quote.cost]
        revenue = sum(
            o.total - o.quote.snapshot.get("extras", {}).get("tax", 0) for o in costed
        )
        profit = revenue - sum(o.quote.cost for o in costed)
        weekly = []
        for i in range(4):
            start = today + timedelta(days=i * 7)
            end = start + timedelta(days=6)
            outstanding = sum(
                o.balance
                for o in confirmed
                if o.promised and start <= o.promised <= end
            )
            weekly.append((start, end, outstanding))
        return dict(
            weeks=weekly,
            profit=profit,
            costed=len(costed),
            margin=round(100 * profit / revenue, 1) if revenue else None,
            payments=sum(o.paid for o in confirmed),
            reconcile=[o for o in confirmed if o.balance and (o.delivered or o.paid)],
        )
    if role in {"make", "ship", "qc", "art", "care"}:
        jobs = []
        for o in active:
            if role not in o.tasks:
                continue
            for l in o.lines.all():
                n = {
                    "make": l.remaining + l.failed,
                    "ship": l.packable,
                    "qc": l.pending,
                    "art": (
                        l.qty
                        if not l.proof or l.proof.status == "changes requested"
                        else 0
                    ),
                    "care": l.qty if o.issue else l.shipped - l.delivered,
                }[role]
                if n:
                    jobs.append((o, l, n))
        operators = (
            Event.objects.filter(
                brand=brand,
                role="make",
                action__in=["Make", "Repair"],
                order__in=active,
            )
            .select_related("actor", "order")
            .order_by("-pk")[:12]
            if role == "make"
            else []
        )
        return dict(job_cards=jobs, operators=operators)
    return {}


@login_required
@require_POST
@transaction.atomic
def move_lead(req, pk):
    order = get_object_or_404(Order.objects.select_for_update(), pk=pk)
    if "sales" not in roles(req.user, order.brand_id):
        raise Http404
    lane = req.POST.get("lane")
    if lane not in LANES:
        return HttpResponse(status=400)
    if (
        order.accepted
        or order.cancelled
        or order.closed
        or req.POST.get("version") != str(order.version)
    ):
        messages.warning(
            req, "This lead changed. Check the current lane before moving it."
        )
    elif lane != order.followup_lane:
        order.followup_lane = lane
        order.version += 1
        order.save(update_fields=["followup_lane", "version"])
        event(order, req.user, "sales", "Lead moved", LANES[lane])
    return redirect(f"/staff/{order.brand_id}/sales/#bench")


@login_required
@require_POST
@transaction.atomic
def photo(req, pk):
    o = get_object_or_404(Order.objects.select_for_update(), pk=pk)
    role = req.POST.get("role")
    if role not in {"make", "qc"} or role not in roles(req.user, o.brand_id):
        raise Http404
    try:
        require(
            str(o.version) == req.POST.get("version"),
            "Order changed. Reload and try again.",
        )
        if req.POST.get("hide"):
            record = get_object_or_404(
                WorkshopPhoto, order=o, role=role, pk=req.POST["hide"], shared=True
            )
            record.shared = False
            record.save(update_fields=["shared"])
            event(o, req.user, role, "Withdrew photo from buyer portal")
        else:
            require(
                o.released and not o.cancelled and not o.closed,
                "Only active workshop jobs accept photos.",
            )
            require(o.photos.count() < 30, "Photo limit reached.")
            shared = role == "make" and req.POST.get("share") == "yes"
            caption = text(req.POST, "caption", 240)
            record = WorkshopPhoto.objects.create(
                order=o,
                role=role,
                caption=caption,
                image=clean_image(req.FILES.get("photo")),
                author=req.user,
                shared=shared,
            )
            e = event(
                o,
                req.user,
                role,
                "Workshop photo shared" if shared else "Internal workshop photo",
                # Keep withdrawn captions out of the permanent buyer timeline.
                "" if shared else caption,
                public=shared,
            )
            if role == "qc":
                handoff(e, {"make": "QC photo available for review"})
        o.version += 1
        o.save(update_fields=["version"])
    except ValueError as exc:
        messages.error(req, str(exc))
    return redirect(f"/order/{pk}/?role={role}#photos")


@login_required
@never_cache
def image(req, pk, id):
    o, rs, buyer = scope(req, pk)
    entry = get_object_or_404(WorkshopPhoto, order=o, pk=id)
    if not (rs & PHOTO_TEAMS or (buyer and entry.shared and entry.role == "make")):
        raise Http404
    return FileResponse(entry.image.open(), content_type="image/png")


@login_required
def code_image(req, pk, line):
    o, rs, buyer = scope(req, pk)
    if not rs & LABEL_TEAMS:
        raise Http404
    item = get_object_or_404(Line, order=o, pk=line)
    stream = BytesIO()
    qrcode.make(f"{o.ref}/{item.pk}").save(stream, format="PNG")
    return HttpResponse(stream.getvalue(), content_type="image/png")
