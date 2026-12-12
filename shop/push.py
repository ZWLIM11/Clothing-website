"""Web Push for the single-process pilot. The outbox is committed with the order."""

import base64
import hashlib
import json
import logging
import re
import threading
from datetime import timedelta
from urllib.parse import urlsplit

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings
from django.db import connections, transaction
from django.db.models import Q
from django.utils import timezone
from py_vapid import Vapid
from pywebpush import WebPushException, webpush

from .models import (
    BRANDS,
    ROLES,
    Grant,
    PushDelivery,
    PushPreference,
    PushSubscription,
)

log = logging.getLogger(__name__)
_LIFETIME = 3600
_PROVIDERS = re.compile(
    r"https://(?:[a-z0-9-]+(?:\.[a-z0-9-]+)*\.push\.apple\.com|fcm\.googleapis\.com"
    r"|updates\.push\.services\.mozilla\.com|[a-z0-9-]+(?:\.[a-z0-9-]+)*\.notify\.windows\.com)"
    r"/[a-zA-Z0-9._~:/?&%=+-]+"
)


def signing_key():
    # Stable across deploys. Domain separation keeps the Django secret private.
    material = HKDF(
        algorithm=hashes.SHA256(),
        length=48,
        salt=None,
        info=b"cy-memoire/web-push/vapid/v1",
    ).derive(settings.SECRET_KEY.encode())
    curve = ec.SECP256R1()
    scalar = 1 + int.from_bytes(material, "big") % (curve.group_order - 1)
    return ec.derive_private_key(scalar, curve)


def public_key():
    point = (
        signing_key()
        .public_key()
        .public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
    )
    return base64.urlsafe_b64encode(point).decode().rstrip("=")


def validate_subscription(data):
    endpoint = data["endpoint"]
    if len(endpoint) > 2048 or not _PROVIDERS.fullmatch(endpoint):
        raise ValueError("Unsupported push provider")
    p256dh, auth = data["keys"]["p256dh"], data["keys"]["auth"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{87}", p256dh) or not re.fullmatch(
        r"[A-Za-z0-9_-]{22}", auth
    ):
        raise ValueError("Invalid subscription keys")
    point = base64.urlsafe_b64decode(p256dh + "=")
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
    return dict(endpoint=endpoint, p256dh=p256dh, auth=auth)


class ProviderSession(requests.Session):
    def post(self, url, **kwargs):
        return super().post(url, allow_redirects=False, **kwargs)


def transmit(device, payload, ttl=60):
    """Return provider status only. Exceptions may contain private subscription URLs."""
    try:
        info = validate_subscription(
            {
                "endpoint": device.endpoint,
                "keys": {"p256dh": device.p256dh, "auth": device.auth},
            }
        )
        host = urlsplit(settings.SITE_URL).hostname
        with ProviderSession() as session:
            response = webpush(
                subscription_info={"endpoint": info.pop("endpoint"), "keys": info},
                data=json.dumps(payload),
                vapid_private_key=Vapid(signing_key()),
                vapid_claims={"sub": f"https://{host}"},
                headers={"Urgency": "high"},
                requests_session=session,
                timeout=(3, 5),
                ttl=ttl,
            )
            return response.status_code
    except WebPushException as exc:
        return exc.status_code or 503
    except requests.RequestException:
        return 503
    except Exception:
        log.error("Push encryption or configuration error")
        return 500


def preferences(brand, user):
    rules = PushPreference.objects.filter(brand=brand).filter(
        Q(user=None) | Q(user=user)
    )
    defaults, personal = {}, {}
    for rule in rules:
        (defaults if rule.user_id is None else personal)[rule.team] = rule.mode
    return defaults, personal


def enqueue(event, rows):
    recipients = Grant.objects.filter(
        brand_id=event.brand_id, role__in=[row.team for row in rows]
    ).values("user_id")
    devices = PushSubscription.objects.filter(user__is_active=True).filter(
        Q(user__is_superuser=True) | Q(user_id__in=recipients)
    )
    jobs = [
        PushDelivery(event=event, subscription_id=pk)
        for pk in devices.values_list("pk", flat=True)
    ]
    if jobs:
        PushDelivery.objects.bulk_create(jobs)
        transaction.on_commit(wake, robust=True)


def notification(job):
    """Check current permissions and preferences again, including on every retry."""
    event, user = job.event, job.subscription.user
    if (
        not user.is_active
        or not event.order_id
        or event.order.brand_id != event.brand_id
    ):
        return
    rows = event.handoffs.order_by("-exception", "pk")
    if not user.is_superuser:
        roles = Grant.objects.filter(user=user, brand_id=event.brand_id).values("role")
        rows = rows.filter(team__in=roles)
    defaults, personal = preferences(event.brand_id, user)
    targets = []
    for row in rows:
        mode = personal.get(row.team, defaults.get(row.team, "sound"))
        if mode == "off" or (mode.startswith("issues") and not row.exception):
            continue
        targets.append((row, mode.endswith("quiet")))
    if not targets:
        return
    # One alert per change even when several of the user's departments receive it.
    first = targets[0][0]
    title = dict(BRANDS)[event.brand_id] + " · " + ROLES[first.team]
    if len(targets) > 1:
        title += f" +{len(targets) - 1}"
    source = ROLES.get(event.role, "Buyer")
    return {
        "title": title,
        "handoff": str(first.pk),
        "body": ("Action needed" if first.exception else "New handoff")
        + f" from {source}. Tap to view.",
        "quiet": all(quiet for _, quiet in targets),
    }


def process(pk):
    job = (
        PushDelivery.objects.select_related("event__order", "subscription__user")
        .filter(pk=pk)
        .first()
    )
    if not job:
        return
    ttl = _LIFETIME - int((timezone.now() - job.event.created).total_seconds())
    message = notification(job) if ttl > 0 else None
    if message:
        status = transmit(job.subscription, message, ttl)
        if status in (404, 410):
            job.subscription.delete()
            return
        if status == 429 or status >= 500 or status == 408:
            if job.attempts < 3:
                delay = (
                    (60, 180, 600)[job.attempts]
                    if status == 429
                    else (8, 30, 120)[job.attempts]
                )
                PushDelivery.objects.filter(pk=pk).update(
                    attempts=job.attempts + 1,
                    due=timezone.now() + timedelta(seconds=delay),
                )
                return
        if not 200 <= status < 300:
            log.warning("Push unavailable, provider status %s", status)
    job.delete()


# No polling when idle. A newly committed order interrupts any retry wait.
_lock = threading.Lock()
_changed = threading.Event()
_running = False


def wake():
    global _running
    with _lock:
        _changed.set()
        if not _running:
            threading.Thread(target=_drain, daemon=True, name="staff-push").start()
            _running = True


def _drain():
    global _running
    try:
        while True:
            _changed.clear()
            row = (
                PushDelivery.objects.order_by("due", "pk")
                .values_list("pk", "due")
                .first()
            )
            if not row:
                break
            pk, due = row
            delay = (due - timezone.now()).total_seconds()
            if delay > 0:
                connections.close_all()
                _changed.wait(delay)
            # The outgoing and incoming process may overlap during deployment.
            # A crashed sender leaves a short lease for the next drain to retry.
            elif PushDelivery.objects.filter(pk=pk, due=due).update(
                due=timezone.now() + timedelta(seconds=45)
            ):
                process(pk)
    except Exception:
        log.error("Staff push queue interrupted. Pending jobs retained.")
    finally:
        connections.close_all()
        with _lock:
            _running = False
            again = _changed.is_set()
        if again:
            wake()
