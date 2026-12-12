import base64
import json
from datetime import timedelta
from unittest.mock import patch

import http_ece
import pyotp
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.core.cache import cache
from django.db import transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from requests import Response

from . import push
from .models import (
    Brand,
    Device,
    Event,
    Grant,
    Order,
    PushDelivery,
    PushPreference,
    PushSubscription,
    ROLES,
    User,
)
from .workflow import handoff


def b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


@override_settings(STAFF_MFA=False, SITE_URL="https://staff.example.org")
class StaffPushTests(TestCase):
    url = "/staff/cy/notifications/"
    api = url + "device/"

    def setUp(self):
        self.brand = Brand.objects.create(code="cy")
        self.gift = Brand.objects.create(code="mg")
        self.user = User.objects.create_user("maker")
        self.buyer = User.objects.create_user("buyer")
        self.grant = Grant.objects.create(user=self.user, brand=self.brand, role="make")
        self.order = Order.objects.create(
            buyer=self.buyer,
            brand=self.brand,
            deadline=timezone.localdate(),
            company="Private buyer",
        )
        self.client.force_login(self.user)
        self.private = ec.generate_private_key(ec.SECP256R1())
        point = self.private.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        self.info = {
            "endpoint": "https://web.push.apple.com/test-only",
            "keys": {"p256dh": b64(point), "auth": b64(b"A" * 16)},
        }
        cache.clear()

    def device(self, action, **kwargs):
        return self.client.post(
            self.api,
            {
                "action": action,
                "subscription": self.info,
                "key": push.public_key(),
                "account": str(self.user.pk),
                **kwargs,
            },
            content_type="application/json",
        )

    def enable(self):
        self.assertTrue(self.device("enable").json()["enabled"])
        return PushSubscription.objects.get(user=self.user)

    def send_work(self, split=True):
        event = Event.objects.create(
            brand=self.brand,
            role="qc",
            action="Private order detail",
            actor=self.buyer,
            order=self.order,
        )
        targets = {"make": "5 failed · private notes"}
        if split:
            targets["ship"] = "7 passed"
        handoff(event, targets, "inspect" if split else "release")
        return event

    def test_permissions_settings_and_opt_in(self):
        self.assertContains(self.client.get(self.url), "Production")
        self.assertNotContains(self.client.get(self.url), 'id="team-ship"')
        self.assertEqual(self.client.get(self.url + "?scope=team").status_code, 403)
        self.assertEqual(self.client.get("/staff/mg/notifications/").status_code, 403)
        self.assertEqual(self.client.get(self.api).status_code, 405)
        self.assertEqual(self.device("test").status_code, 403)
        self.send_work()
        self.assertFalse(PushDelivery.objects.exists())
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(
            self.device("enable", account=str(self.buyer.pk)).status_code, 403
        )
        self.assertFalse(PushSubscription.objects.exists())

    def test_invalid_endpoint_keys_and_stale_ui(self):
        for endpoint in (
            "http://web.push.apple.com/test",
            "https://web.push.apple.com.evil.test/path",
            "https://web.push.apple.com@127.0.0.1/test",
            "https://127.0.0.1/test",
            "https://fcm.googleapis.com:443/test",
            "https://fcm.googleapis.com\\@localhost/test",
        ):
            response = self.device(
                "enable", subscription={**self.info, "endpoint": endpoint}
            )
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.device("enable", key="old").status_code, 409)
        self.assertEqual(self.device("enable", account="other").status_code, 403)
        self.info["keys"]["p256dh"] = "a" * 87
        self.assertEqual(self.device("enable").status_code, 400)
        self.assertFalse(PushSubscription.objects.exists())

    def test_device_controls_and_logout(self):
        sub = self.enable()
        self.assertEqual(self.enable().pk, sub.pk)
        self.assertTrue(self.device("status").json()["enabled"])
        with patch("shop.push.transmit", return_value=201) as transmit:
            self.assertTrue(self.device("test").json()["sent"])
            self.assertFalse(transmit.call_args.args[1]["quiet"])
            self.assertEqual(self.device("test").status_code, 429)
            transmit.assert_called_once()
        self.client.post("/logout/")
        self.assertFalse(PushSubscription.objects.exists())
        self.client.force_login(self.user)
        self.enable()
        self.assertFalse(self.device("disable").json()["enabled"])
        self.assertFalse(PushSubscription.objects.exists())

    def test_team_defaults_overrides_and_current_permissions(self):
        manager = User.objects.create_user("lead")
        Grant.objects.create(user=manager, brand=self.brand, role="manager")
        admin = Client()
        admin.force_login(manager)
        data = {"team_" + k: "sound" for k in ROLES}
        data.update(team_make="issues_quiet", account=manager.pk)
        self.assertEqual(admin.post(self.url + "?scope=team", data).status_code, 302)
        self.assertTrue(
            Event.objects.filter(
                actor=manager, action__contains="push defaults"
            ).exists()
        )
        self.assertFalse(PushPreference.objects.filter(brand=self.gift).exists())
        self.enable()
        routine = self.send_work(False)
        self.assertIsNone(push.notification(PushDelivery.objects.get(event=routine)))
        event = self.send_work()
        job = PushDelivery.objects.get(event=event)
        self.assertTrue(push.notification(job)["quiet"])
        for mode, expected in [("sound", False), ("off", None), ("inherit", True)]:
            self.client.post(self.url, {"team_make": mode, "account": self.user.pk})
            message = push.notification(job)
            self.assertEqual(message and message["quiet"], expected)
        self.grant.delete()
        with patch("shop.push.transmit") as transmit:
            push.process(job.pk)
            transmit.assert_not_called()
        self.assertFalse(PushDelivery.objects.filter(event=event).exists())

    def test_split_delivery_privacy_and_routing(self):
        self.enable()
        Grant.objects.create(user=self.user, brand=self.brand, role="ship")
        with patch("shop.push.wake") as wake, self.captureOnCommitCallbacks(
            execute=True
        ):
            event = self.send_work()
            wake.assert_not_called()
        wake.assert_called_once()
        job = PushDelivery.objects.get()
        data = push.notification(job)
        self.assertNotIn("private", json.dumps(data).lower())
        self.assertNotIn(str(self.order.pk), json.dumps(data))
        self.assertIn("Production +1", data["title"])
        link = f"/staff/alert/{data['handoff']}/"
        self.assertRedirects(
            self.client.get(link),
            f"/order/{self.order.pk}/?role=make",
            fetch_redirect_response=False,
        )
        self.grant.delete()
        self.assertEqual(self.client.get(link).status_code, 403)
        self.assertEqual(
            push.notification(job)["handoff"], str(event.handoffs.get(team="ship").pk)
        )
        self.client.logout()
        self.assertRedirects(
            self.client.get(link), "/login/?next=" + link, fetch_redirect_response=False
        )

    def test_retry_expiry_rollback_and_seller_scope(self):
        self.enable()
        with transaction.atomic():
            self.send_work()
            transaction.set_rollback(True)
        self.assertFalse(PushDelivery.objects.exists())
        self.send_work()
        job = PushDelivery.objects.get()
        with patch("shop.push.transmit", side_effect=[503, 410]):
            push.process(job.pk)
            job.refresh_from_db()
            self.assertEqual(job.attempts, 1)
            self.assertGreater(job.due, timezone.now())
            push.process(job.pk)
        self.assertFalse(PushSubscription.objects.exists())
        self.assertFalse(PushDelivery.objects.exists())
        self.enable()
        event = self.send_work()
        Event.objects.filter(pk=event.pk).update(
            created=timezone.now() - timedelta(hours=2)
        )
        with patch("shop.push.transmit") as transmit:
            push.process(PushDelivery.objects.get().pk)
            transmit.assert_not_called()
        self.grant.brand = self.gift
        self.grant.save()
        self.send_work()
        self.assertFalse(PushDelivery.objects.exists())

    def test_encrypted_webpush_with_redirects_disabled(self):
        sub = self.enable()
        self.send_work()
        message = push.notification(PushDelivery.objects.get())
        response = Response()
        response.status_code = 201
        response._content = b""
        with patch("requests.Session.post", return_value=response) as post:
            self.assertEqual(push.transmit(sub, message), 201)
            request = post.call_args.kwargs
            self.assertFalse(request["allow_redirects"])
            headers = {k.lower(): v for k, v in request["headers"].items()}
            self.assertIn("vapid t=", headers["authorization"])
            self.assertIn(push.public_key(), headers["authorization"])
            self.assertEqual(headers["content-encoding"], "aes128gcm")
            decrypted = http_ece.decrypt(
                request["data"], private_key=self.private, auth_secret=b"A" * 16
            )
            self.assertEqual(json.loads(decrypted), message)
            response.status_code = 410
            self.assertEqual(push.transmit(sub, message), 410)

    @override_settings(STAFF_MFA=True)
    def test_mfa_deep_link_and_worker(self):
        self.assertEqual(self.client.get("/staff-push.js").status_code, 200)
        self.assertRedirects(
            self.device("enable"), "/mfa/", fetch_redirect_response=False
        )
        row = self.send_work().handoffs.get(team="make")
        path = f"/staff/alert/{row.pk}/"
        self.assertRedirects(
            self.client.get(path), "/mfa/", fetch_redirect_response=False
        )
        secret = pyotp.random_base32()
        Device.objects.create(user=self.user, secret=secret)
        verified = self.client.post("/mfa/", {"code": pyotp.TOTP(secret).now()})
        self.assertRedirects(verified, path, fetch_redirect_response=False)
        self.assertRedirects(
            self.client.get(path),
            f"/order/{self.order.pk}/?role=make",
            fetch_redirect_response=False,
        )
