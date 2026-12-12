"""Private, seller-specific attendance and expense tools for the pilot."""

import csv
from datetime import date
from decimal import Decimal
from io import StringIO
import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .models import Brand, User, Expense, LeaveRequest, Order, Shift, ROLES
from .views import navigation
from .workflow import roles, require, amount, day, event, number

CATEGORIES = ("Materials", "Freight", "Equipment", "Packaging", "Utilities", "Other")
HEADERS = ["date", "reference", "category", "amount_rm"]


def expense_row(data, brand, actor):
    ref = data.get("reference", "").strip().upper()
    require(
        re.fullmatch(r"[A-Z0-9][A-Z0-9./_-]{0,63}", ref),
        "Enter a unique receipt reference using letters, digits, dots, slashes, dashes or underscores.",
    )
    category = data.get("category")
    require(category in CATEGORIES, "Select an available expense category.")
    try:
        entry_date = date.fromisoformat(data.get("date", ""))
    except ValueError:
        raise ValueError("Use YYYY-MM-DD for dates.")
    require(
        entry_date <= timezone.localdate(), "Expenses cannot be dated in the future."
    )
    return Expense(
        brand=brand,
        recorded_by=actor,
        reference=ref,
        category=category,
        amount=amount(data.get("amount_rm")),
        date=entry_date,
    )


def csv_rows(file, brand, actor):
    require(file and 0 < file.size <= 65536, "Choose a UTF-8 CSV up to 64 KB.")
    try:
        reader = csv.reader(StringIO(file.read().decode("utf-8-sig")), strict=True)
        require(
            next(reader, None) == HEADERS,
            "Use the columns from the CSV template in order.",
        )
        entries = []
        for values in reader:
            if not values:
                continue
            require(
                len(entries) < 100 and len(values) == 4,
                "Import up to 100 rows of four columns.",
            )
            entries.append(expense_row(dict(zip(HEADERS, values)), brand, actor))
    except (UnicodeError, csv.Error):
        raise ValueError("Choose a UTF-8 CSV exported from your spreadsheet.")
    require(entries, "The CSV contains no expenses.")
    return entries


def download(brand, template):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="expenses.csv"'
    writer = csv.writer(response)
    writer.writerow(HEADERS)
    if not template:
        for e in Expense.objects.filter(brand=brand).order_by("-date", "reference"):
            writer.writerow(
                [
                    e.date.isoformat(),
                    e.reference,
                    e.category,
                    f"{Decimal(e.amount)/100:.2f}",
                ]
            )
    return response


@transaction.atomic
def submit(req, brand, teams):
    actor = req.user
    data = req.POST
    action = data.get("action")
    now = timezone.now()
    User.objects.select_for_update().get(pk=actor.pk)
    if action == "start":
        require(
            not Shift.objects.filter(brand=brand, user=actor, finished=None).exists(),
            "Your shift is already running.",
        )
        order = None
        if data.get("job"):
            if "make" not in teams:
                raise PermissionDenied
            from uuid import UUID

            order = get_object_or_404(
                Order,
                brand=brand,
                pk=UUID(data["job"]),
                released=True,
                closed=False,
                cancelled=False,
                hold=False,
            )
        Shift.objects.create(brand=brand, user=actor, order=order)
        return "Shift started."
    if action == "stop":
        changed = Shift.objects.filter(brand=brand, user=actor, finished=None).update(
            finished=now
        )
        require(changed, "No active shift.")
        return "Shift ended."
    if action == "leave":
        start, end = day(data.get("start")), day(data.get("end"))
        require(start <= end, "Select an end date on or after the start.")
        overlap = LeaveRequest.objects.filter(
            brand=brand, user=actor, start__lte=end, end__gte=start
        ).exclude(status__in=["Declined", "Withdrawn"])
        require(
            not overlap.exists(), "A leave request already covers part of that period."
        )
        LeaveRequest.objects.create(brand=brand, user=actor, start=start, end=end)
        return "Leave request submitted for manager review."
    if action in ("Approved", "Declined", "Withdrawn"):
        entry = get_object_or_404(
            LeaveRequest.objects.select_for_update(),
            brand=brand,
            pk=number(data.get("entry"), 1, 10**12),
        )
        if action == "Withdrawn":
            if actor != entry.user:
                raise PermissionDenied
        elif "manager" not in teams or entry.user_id == actor.pk:
            raise PermissionDenied
        require(entry.status == "Pending", "This request has already changed.")
        entry.status = action
        entry.reviewer = actor
        entry.decided = now
        entry.save(update_fields=["status", "reviewer", "decided"])
        return "Leave request updated."
    if action in ("record", "import"):
        if not teams & {"manager", "finance"}:
            raise PermissionDenied
        entries = (
            csv_rows(req.FILES.get("file"), brand, actor)
            if action == "import"
            else [expense_row(data, brand, actor)]
        )
        Expense.objects.bulk_create(entries)
        event(
            None,
            actor,
            "finance" if "finance" in teams else "manager",
            "Expenses recorded",
            f"{len(entries)} entries",
            brand=brand,
        )
        return "Saved " + str(len(entries)) + " expense entries."
    raise ValueError("Choose a valid action.")


@login_required
@require_http_methods(["GET", "POST"])
def team(req, code):
    brand = get_object_or_404(Brand, pk=code)
    teams = roles(req.user, brand)
    if not teams:
        raise PermissionDenied
    req.brand_code = code
    ledger = bool(teams & {"manager", "finance"})
    manager = "manager" in teams
    if req.method == "POST":
        try:
            messages.success(req, submit(req, brand, teams))
        except ValueError as exc:
            messages.error(req, str(exc))
        except IntegrityError:
            messages.error(
                req,
                "Duplicate entry. No rows were imported. Check receipt references and retry.",
            )
        anchor = "#expenses" if req.POST.get("action") in ("record", "import") else ""
        return redirect(req.path + anchor)
    if req.GET.get("download"):
        if not ledger:
            raise PermissionDenied
        return download(brand, req.GET["download"] == "template")
    role = next(k for k in ROLES if k in teams)
    ctx = navigation(req, brand, role)
    today = timezone.localdate()
    shifts = (
        Shift.objects.filter(brand=brand)
        .select_related("user", "order")
        .order_by("-started")
    )
    requests = (
        LeaveRequest.objects.filter(brand=brand)
        .select_related("user", "reviewer")
        .order_by("-pk")
    )
    current = shifts.filter(user=req.user, finished=None).first()
    visible = list((shifts if manager else shifts.filter(user=req.user))[:40])
    now = timezone.now()
    for s in visible:
        minutes = int(((s.finished or now) - s.started).total_seconds() // 60)
        s.duration = f"{minutes//60}h {minutes%60:02}m"
    ctx.update(
        manager=manager,
        ledger=ledger,
        current=current,
        shifts=visible,
        leave=requests.filter(user=req.user)[:20],
        today=today,
        categories=CATEGORIES,
    )
    if manager:
        ctx["pending_leave"] = requests.filter(status="Pending").exclude(user=req.user)
        ctx["approved_leave"] = requests.filter(
            status="Approved", end__gte=today
        ).order_by("start")
    if "make" in teams:
        ctx["jobs"] = Order.objects.filter(
            brand=brand, released=True, closed=False, cancelled=False, hold=False
        ).order_by("deadline")
    if ledger:
        expenses = Expense.objects.filter(brand=brand).order_by("-date", "-pk")
        from django.db.models import Sum

        ctx["expenses"] = expenses[:30]
        ctx["month_total"] = (
            expenses.filter(date__gte=today.replace(day=1)).aggregate(
                total=Sum("amount")
            )["total"]
            or 0
        )
    return render(req, "team.html", ctx)
