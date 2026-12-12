"""Private staff inbox and change-only SSE for the single-process pilot.

No order data travels in the stream. Every refresh goes back through the
normal permissions and filters. Database revisions cover reconnects and WSGI.
"""

import asyncio
from hashlib import sha256
from threading import Lock

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import connection, transaction
from django.db.models import Count, Exists, Max, OuterRef
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.http import HttpResponse, StreamingHttpResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import Brand, Device, Event, Grant, Handoff, User
from .workflow import roles

_listeners = set()
_lock = Lock()


def notify(brand_id=None, user_id=None):
    with _lock:
        for loop, signal, stores, uid in _listeners:
            if (not brand_id or brand_id in stores) and (not user_id or uid == user_id):
                loop.call_soon_threadsafe(signal.set)


@receiver(post_save, sender=Event)
@receiver(post_save, sender=Grant)
@receiver(post_delete, sender=Grant)
@receiver(post_delete, sender=Device)
@receiver(post_save, sender=User)
def changed(sender, instance, update_fields=None, **kwargs):
    if sender == User and update_fields == {"last_login"}:
        return
    # Editing a grant may move access between sellers. Recheck both sides.
    brand_id = instance.brand_id if sender == Event else None
    transaction.on_commit(lambda: notify(brand_id), robust=True)


async def hints(stores, uid):
    signal = asyncio.Event()
    key = (asyncio.get_running_loop(), signal, frozenset(stores), uid)
    with _lock:
        _listeners.add(key)
    try:
        # Register before the initial sync to close the page-load race.
        yield "retry: 3000\ndata: ready\n\n"
        while True:
            try:
                await asyncio.wait_for(signal.wait(), timeout=15)
            except asyncio.TimeoutError:
                yield "data: heartbeat\n\n"
            else:
                signal.clear()
                yield "data: changed\n\n"
    finally:
        with _lock:
            _listeners.discard(key)


def stores_for(user, code, role):
    if role == "manager":
        return sorted(b.pk for b in Brand.objects.all() if role in roles(user, b))
    return [code]


@login_required
@require_GET
def stream(request, code, role):
    if role not in roles(request.user, code):
        raise PermissionDenied
    if not hasattr(request, "scope"):
        return HttpResponse(status=204)  # WSGI has no asynchronous streaming
    stores = stores_for(request.user, code, role)
    if not connection.in_atomic_block:
        connection.close()  # no database connection held for an idle listener
    return StreamingHttpResponse(
        hints(stores, request.user.pk),
        content_type="text/event-stream",
        headers={"X-Accel-Buffering": "no"},
    )


def visible(code, allowed):
    return Handoff.objects.filter(
        event__brand_id=code, event__order__brand_id=code, team__in=allowed
    )


def stamp(user, code, role, allowed):
    stores = stores_for(user, code, role)
    changes = Event.objects.filter(brand_id__in=stores).aggregate(
        last=Max("pk"), n=Count("pk")
    )
    grants = (
        list(
            Grant.objects.filter(brand_id=code)
            .order_by("pk")
            .values_list("user_id", "role", "user__username")
        )
        if role == "audit"
        else []
    )
    read = visible(code, allowed).filter(read_by=user).count()
    key = (
        user.pk,
        user.is_superuser,
        role,
        stores,
        sorted(allowed),
        timezone.localdate(),
        changes,
        grants,
    )
    return sha256(str(key).encode()).hexdigest() + "." + str(read)


def feed(user, code, allowed):
    seen = Handoff.read_by.through.objects.filter(user=user, handoff_id=OuterRef("pk"))
    alerts = visible(code, allowed).annotate(seen=Exists(seen))
    return dict(
        incoming=alerts.select_related("event__order").order_by("seen", "-pk")[:25],
        unread=alerts.filter(seen=False).count(),
    )


@login_required
@require_POST
@transaction.atomic
def mark_read(request, code):
    allowed = roles(request.user, code)
    if not allowed:
        raise PermissionDenied
    # Only acknowledge entries the viewer actually saw, never a later arrival.
    ids = request.POST.getlist("id")
    if not 1 <= len(ids) <= 25 or any(
        not i.isascii() or not i.isdigit() or len(i) > 18 for i in ids
    ):
        return HttpResponse(status=400)
    items = visible(code, allowed).filter(pk__in=ids)
    if items.count() != len(set(ids)):
        raise PermissionDenied
    Handoff.read_by.through.objects.bulk_create(
        [
            Handoff.read_by.through(handoff_id=h.pk, user_id=request.user.pk)
            for h in items
        ],
        ignore_conflicts=True,
    )
    transaction.on_commit(lambda: notify(code, request.user.pk), robust=True)
    return HttpResponse(status=204)
