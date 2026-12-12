import time, hashlib, base64, io
import pyotp, qrcode
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.contrib.auth.decorators import login_required
from .models import Device, Grant

# Chrome checks cross-document transition opt-in before external CSS can arrive.
# Allow only this exact early style, never arbitrary inline CSS.
TRANSITION = "@media(prefers-reduced-motion:no-preference){@view-transition{navigation:auto}}"
TRANSITION_HASH = base64.b64encode(hashlib.sha256(TRANSITION.encode()).digest()).decode()


def limited(request):
    ip = request.META.get("REMOTE_ADDR", "")
    key = (
        "limit:"
        + hashlib.sha256((ip + request.path.split("/")[1]).encode()).hexdigest()
    )
    cache.add(key, 0, 300)
    return cache.incr(key) > 25


class Guard:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        u = request.user
        p = request.path
        if (
            request.method == "POST"
            and p.startswith(
                ("/login/", "/register/", "/reset/", "/mfa/", "/admin/login/", "/account/change-password/")
            )
            and limited(request)
        ):
            return HttpResponse("Too many attempts. Retry in five minutes.", status=429)
        if (
            u.is_authenticated
            and settings.STAFF_MFA
            and p not in ["/mfa/", "/logout/", "/staff-push.js"]
            and (u.is_staff or Grant.objects.filter(user=u).exists())
        ):
            if not Device.objects.filter(
                user=u, pk=request.session.get("verified_device")
            ).exists():
                if request.method == "GET" and p.startswith("/staff/alert/"):
                    request.session["push_destination"] = p
                return redirect("/mfa/")
        request.transition_css = TRANSITION
        response = self.get_response(request)
        response["Content-Security-Policy"] = (
            f"default-src 'self'; img-src 'self' data:; style-src 'self' 'sha256-{TRANSITION_HASH}'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        if p.startswith("/admin/"):
            response["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'"
            )
        if getattr(request, "store_public", False):
            policy = response["Content-Security-Policy"].replace("img-src 'self' data:", "img-src 'self' data: blob:")
            if getattr(request,"store_analytics",False):
                policy = policy.replace("script-src 'self'", "script-src 'self' https://www.googletagmanager.com")
                policy += "; connect-src 'self' https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com"
            response["Content-Security-Policy"] = policy
        if u.is_authenticated or p.startswith(("/activate/", "/reset/")):
            response["Cache-Control"] = "private, no-store"
        return response


@login_required
@transaction.atomic
def mfa(request):
    u = request.user
    from django.contrib.auth.models import User

    User.objects.select_for_update().get(pk=u.pk)
    device = Device.objects.select_for_update().filter(user=u).first()
    secret = (
        device.secret
        if device
        else request.session.setdefault("enrol", pyotp.random_base32())
    )
    otp = pyotp.TOTP(secret)
    error = ""
    if request.method == "POST":
        step = int(time.time()) // 30
        if otp.verify(request.POST.get("code", "")) and (
            not device or step > device.counter
        ):
            device, _ = Device.objects.update_or_create(
                user=u, defaults={"secret": secret, "counter": step}
            )
            request.session.cycle_key()
            request.session["verified_device"] = device.pk
            request.session.pop("enrol", None)
            return redirect(request.session.pop("push_destination", "/staff/"))
        error = "Use a fresh six-digit code."
    qr = ""
    if not device:
        buf = io.BytesIO()
        qrcode.make(otp.provisioning_uri(u.username, issuer_name="CY Memoire")).save(
            buf, format="PNG"
        )
        qr = base64.b64encode(buf.getvalue()).decode()
    return render(
        request,
        "account.html",
        dict(title="Staff verification", qr=qr, otp=True, error=error),
    )
