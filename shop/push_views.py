import hashlib
import json
from pathlib import Path
from uuid import UUID

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.dispatch import receiver
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from . import push, views
from .models import (
    BRANDS,
    Brand,
    Event,
    Handoff,
    PUSH_MODES,
    PushPreference,
    PushSubscription,
    ROLES,
)
from .workflow import roles

_COOKIE = "staff_push_device"


@require_GET
def worker(request):
    return HttpResponse(
        Path(__file__).with_name("staff-push.js").read_bytes(),
        content_type="application/javascript",
        headers={"Cache-Control": "no-cache"},
    )


def device_id(request):
    try:
        return UUID(request.get_signed_cookie(_COOKIE, default="", salt="staff-push"))
    except ValueError:
        return None


@receiver(user_logged_out)
@receiver(user_logged_in)
def disconnect_shared_device(sender, request, user, signal, **kwargs):
    pk = request and device_id(request)
    if pk:
        current = PushSubscription.objects.filter(pk=pk)
        if signal is user_logged_in:
            current = current.exclude(user=user)
        current.delete()


@login_required
@require_GET
def incoming(request, pk):
    row = get_object_or_404(Handoff.objects.select_related("event__order"), pk=pk)
    event = row.event
    if (
        not event.order_id
        or event.order.brand_id != event.brand_id
        or row.team not in roles(request.user, event.brand_id)
    ):
        raise PermissionDenied
    return redirect(f"/order/{event.order_id}/?role={row.team}")


@login_required
@require_http_methods(["GET", "POST"])
def preferences(request, code):
    brand = get_object_or_404(Brand, pk=code)
    request.brand_code = code
    allowed = roles(request.user, brand)
    team_keys = [key for key in ROLES if key in allowed]
    if not team_keys:
        raise PermissionDenied
    manager = "manager" in allowed
    shared = request.GET.get("scope") == "team"
    if shared and not manager:
        raise PermissionDenied
    keys = list(ROLES) if shared else team_keys
    modes = dict(PUSH_MODES)
    if request.method == "POST":
        if request.POST.get("account") != str(request.user.pk):
            raise PermissionDenied
        if request.POST.get("disconnect") == "all":
            PushSubscription.objects.filter(user=request.user).delete()
            messages.success(request, "Push notifications stopped on all your devices.")
            return redirect(request.get_full_path())
        rules = {key: request.POST.get("team_" + key) for key in keys}
        if any(v not in modes and (shared or v != "inherit") for v in rules.values()):
            return HttpResponseBadRequest(
                "Check your departments and reopen notification settings."
            )
        with transaction.atomic():
            changed = []
            for key, mode in rules.items():
                rule = dict(
                    brand=brand, team=key, user=None if shared else request.user
                )
                if mode == "inherit":
                    PushPreference.objects.filter(**rule).delete()
                else:
                    _, created = PushPreference.objects.get_or_create(
                        **rule, defaults={"mode": mode}
                    )
                    if created or PushPreference.objects.filter(**rule).exclude(
                        mode=mode
                    ).update(mode=mode):
                        changed.append(key)
            if shared and changed:
                Event.objects.create(
                    actor=request.user,
                    role="manager",
                    brand=brand,
                    action="Department push defaults changed",
                    detail=", ".join(f"{k}={rules[k]}" for k in changed),
                )
        messages.success(
            request,
            (
                "Department defaults saved."
                if shared
                else "Your notification settings are saved."
            ),
        )
        return redirect(request.get_full_path())

    defaults, personal = push.preferences(brand, request.user)
    rows = []
    for key in keys:
        default = defaults.get(key, "sound")
        rows.append(
            dict(
                key=key,
                name=ROLES[key],
                default=modes[default],
                selected=default if shared else personal.get(key, "inherit"),
            )
        )
    ctx = views.navigation(request, brand, team_keys[0])
    ctx.update(
        push_settings=True,
        shared=shared,
        can_manage=manager,
        rows=rows,
        modes=PUSH_MODES,
        public_key=push.public_key(),
        sellers=[b for b in Brand.objects.all() if roles(request.user, b)],
        device_count=PushSubscription.objects.filter(user=request.user).count(),
    )
    return render(request, "push_settings.html", ctx)


@login_required
@require_POST
def device(request, code):
    if code not in dict(BRANDS) or not roles(request.user, code):
        raise PermissionDenied
    if request.content_type != "application/json" or len(request.body) > 8192:
        return JsonResponse({"error": "Invalid request."}, status=400)
    try:
        data = json.loads(request.body)
        action = data["action"]
        if data["account"] != str(request.user.pk):
            raise PermissionDenied
        values = push.validate_subscription(data["subscription"])
    except (ValueError, KeyError, TypeError):
        return JsonResponse(
            {"error": "Unsupported push subscription. Try Safari or Chrome."},
            status=400,
        )

    fingerprint = hashlib.sha256(values["endpoint"].encode()).hexdigest()
    pk = device_id(request)
    own = PushSubscription.objects.filter(
        user=request.user, pk=pk, fingerprint=fingerprint
    )
    if action == "status":
        return JsonResponse({"enabled": own.filter(**values).exists()})
    if action == "enable":
        if data.get("key") != push.public_key():
            return JsonResponse(
                {"error": "Reload to use the current notification key."}, status=409
            )
        with transaction.atomic():
            if pk:
                PushSubscription.objects.filter(pk=pk).exclude(
                    fingerprint=fingerprint
                ).delete()
            sub, _ = PushSubscription.objects.get_or_create(
                fingerprint=fingerprint, defaults={**values, "user": request.user}
            )
            if (
                sub.user_id != request.user.pk
                or sub.p256dh != values["p256dh"]
                or sub.auth != values["auth"]
            ):
                return JsonResponse(
                    {"error": "Reconnect this browser with a new subscription."},
                    status=409,
                )
        response = JsonResponse(
            {
                "enabled": True,
                "count": PushSubscription.objects.filter(user=request.user).count(),
            }
        )
        response.set_signed_cookie(
            _COOKIE,
            str(sub.pk),
            salt="staff-push",
            max_age=31536000,
            httponly=True,
            samesite="Lax",
            secure=settings.SESSION_COOKIE_SECURE,
        )
        return response
    if action == "disable":
        own.delete()
        response = JsonResponse(
            {
                "enabled": False,
                "count": PushSubscription.objects.filter(user=request.user).count(),
            }
        )
        response.delete_cookie(_COOKIE)
        return response
    if action == "test":
        sub = own.first()
        if not sub:
            return JsonResponse({"error": "Enable this device first."}, status=403)
        if not cache.add(f"push-test:{request.user.pk}", 1, 10):
            return JsonResponse(
                {"error": "Wait 10 seconds before another test."}, status=429
            )
        status = push.transmit(
            sub,
            {
                "title": "CM Operations",
                "body": "Your test alert is here. This device is connected.",
                "seller": code,
                "quiet": False,
            },
        )
        if status in (404, 410):
            sub.delete()
            return JsonResponse(
                {"error": "This subscription expired. Enable it again."}, status=410
            )
        if not 200 <= status < 300:
            return JsonResponse(
                {"error": "The push service did not accept the test. Try again later."},
                status=502,
            )
        return JsonResponse({"sent": True})
    return JsonResponse({"error": "Unknown action."}, status=400)
