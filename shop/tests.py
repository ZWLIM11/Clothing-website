import io, tempfile, shutil
from datetime import timedelta
from PIL import Image
from django.test import TestCase, override_settings
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core import mail
from .workflow import *


def image():
    b = io.BytesIO()
    Image.new("RGB", (32, 32), "navy").save(b, "PNG")
    return SimpleUploadedFile("proof.png", b.getvalue(), content_type="image/png")


class SystemTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.temp = tempfile.mkdtemp()
        cls.settings_override = override_settings(MEDIA_ROOT=cls.temp, STAFF_MFA=False)
        cls.settings_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.settings_override.disable()
        shutil.rmtree(cls.temp)
        super().tearDownClass()

    def setUp(self):
        call_command("seed", verbosity=0)
        self.b = Brand.objects.get(pk="cy")
        self.p = Product.objects.get(sku="cy-101")
        self.u = User.objects.create_user("buyer", "buyer@example.test", "pass")
        self.a = User.objects.create_superuser("operator", "op@example.test", "pass")
        self.other = User.objects.create_user("other", "other@example.test", "pass")
        self.dt = str(timezone.localdate() + timedelta(days=25))
        self.item = configure(
            self.p, dict(qty="80", colour="Navy", finish="Embroidery", size_M="80")
        )
        self.brief = dict(company="Sample", address="Test address", deadline=self.dt)
        self.o = checkout(self.u, self.b, [self.item], self.brief, {"logo": image()})
        self.l = self.o.lines.get()
        self.url = "/order/" + str(self.o.pk) + "/"

    def act(self, a, files=None, **params):
        u = self.u if ACTIONS[a] == "buyer" else self.a
        d = dict(
            version=str(self.o.version),
            action=a,
            line=str(self.l.pk),
            **{k: str(v) for k, v in params.items()},
        )
        self.o = transition(self.o.pk, u, d, files or {})
        self.l.refresh_from_db()

    def quote(self):
        self.act("quote", expiry=self.dt, **{"price_" + str(self.l.pk): "48.00"})
        self.act("accept", quote=self.o.quote.pk)

    def ready(self):
        self.quote()
        self.act("proof", {"proof": image()}, spec="75 mm white")
        self.act("approve", proof_id=self.l.proof.pk)
        self.act("pay", amount="1920", reference="deposit")
        s = Stock.objects.get(brand=self.b)
        self.act(
            "purchase",
            stock=s.pk,
            supplier="Test supplier",
            eta=self.dt,
            qty=80,
            cost="800",
        )
        p = self.o.purchases.get()
        self.act("receive", purchase=p.pk, qty=30)
        with self.assertRaises(ValueError):
            self.act("reserve")
        self.act("receive", purchase=p.pk, qty=50)
        self.act("reserve")
        self.act("plan", slot="Monday", promised=self.dt, sample="Approved")
        self.act("release")

    def test_handoff_split_and_repeat_batches(self):
        self.ready()
        self.assertTrue(
            Handoff.objects.filter(event__role="plan", team="make").exists()
        )
        self.act("make", qty=12)
        self.act("make", qty=8)
        self.assertEqual(
            Handoff.objects.filter(event__role="make", team="qc").count(), 2
        )
        self.act("inspect", qty=12, failed=5, reason="Stitch")
        branches = Handoff.objects.filter(event__role="qc")
        self.assertTrue(branches.get(team="make").message.startswith("5 returned"))
        self.assertTrue(branches.get(team="ship").message.startswith("7 passed"))
        self.assertTrue(branches.get(team="make").exception)
        self.assertFalse(branches.get(team="ship").exception)
        with self.assertRaises(ValueError):
            self.act("inspect", qty=9, failed=1, reason="Extra")
        self.assertEqual(branches.count(), 2)
        self.act("ship", qty=7, tracking="First")
        self.assertTrue(
            Handoff.objects.filter(event__role="ship", team="care").exists()
        )

    def test_live_queues_and_private_inboxes(self):
        self.ready()
        grant = Grant.objects.create(user=self.other, brand=self.b, role="qc")
        self.client.force_login(self.other)
        path = "/staff/cy/qc/"
        stamp = self.client.get(path).context["revision"]
        headers = {"X-Desk-Revision": stamp}
        self.assertEqual(self.client.get(path, headers=headers).status_code, 204)
        self.assertEqual(self.client.get(path + "stream/").status_code, 204)
        self.assertEqual(self.client.get("/staff/mg/qc/stream/").status_code, 403)
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            self.act("make", qty=12)
        self.assertTrue(callbacks)
        queue = self.client.get(path + "?focus=pending", headers=headers)
        self.assertContains(queue, "12 for inspection")
        self.assertNotContains(queue, "Work released")
        self.assertNotContains(queue, "<header")
        self.assertEqual(queue.context["unread"], 1)
        self.assertEqual(queue.context["visible_count"], 1)
        self.assertEqual(
            self.client.get(path + "?q=unrelated", headers=headers).context[
                "visible_count"
            ],
            0,
        )
        read = "/staff/cy/inbox/read/"
        alert = Handoff.objects.get(team="qc", event__role="make")
        other = Handoff.objects.get(team="make", event__role="plan")
        self.assertEqual(self.client.post(read, {"id": other.pk}).status_code, 403)
        self.assertEqual(
            self.client.post("/staff/mg/inbox/read/", {"id": alert.pk}).status_code, 403
        )
        self.assertEqual(self.client.post(read, {"id": alert.pk}).status_code, 204)
        self.assertEqual(self.client.get(path).context["unread"], 0)
        self.assertFalse(alert.read_by.filter(pk=self.a.pk).exists())
        grant.delete()
        self.assertEqual(self.client.get(path, headers=headers).status_code, 403)
        self.assertEqual(self.client.get(path+"stream/").status_code, 403)

    def test_end_to_end(self):
        self.ready()
        self.act("make", qty=80)
        self.act("inspect", qty=80, failed=5, reason="Stitch")
        with self.assertRaises(ValueError):
            self.act("ship", qty=80, tracking="A")
        self.act("ship", qty=75, tracking="A")
        self.act("repair", qty=5)
        self.act("inspect", qty=5, failed=0)
        self.act("ship", qty=5, tracking="B")
        for s in self.l.shipments.all():
            self.act("deliver", shipment=s.pk, evidence="Signed")
        with self.assertRaises(ValueError):
            self.act("close")
        self.act("pay", amount="1920", reference="balance")
        self.act("report", issue="Damaged package")
        with self.assertRaises(ValueError):
            self.act("close")
        self.act("resolve", resolution="Replaced")
        self.act("close")
        self.assertTrue(self.o.closed)
        self.assertEqual(self.l.delivered, 80)
        self.assertEqual(Stock.objects.get().on_hand, 0)
        self.client.force_login(self.u)
        for kind in ["quote", "invoice", "delivery"]:
            pk = self.o.quote.pk if kind != "delivery" else self.l.shipments.first().pk
            res = self.client.get(f"/document/{self.o.pk}/{kind}/{pk}/")
            self.assertEqual(res["Content-Type"], "application/pdf")
            self.assertTrue(b"".join(res.streaming_content).startswith(b"%PDF-"))
        call_command("notify_buyers")
        n = len(mail.outbox)
        self.assertGreater(n, 0)
        call_command("notify_buyers")
        self.assertEqual(len(mail.outbox), n)

    def test_versions_and_duplicate_money(self):
        self.quote()
        self.act("proof", {"proof": image()}, spec="v1")
        old = self.l.proof.pk
        self.act("revise", proof_id=old, feedback="Larger")
        self.act("proof", {"proof": image()}, spec="v2")
        with self.assertRaises(ValueError):
            self.act("approve", proof_id=old)
        with self.assertRaises(ValueError):
            self.act("release")
        self.act("pay", amount="100", reference="R")
        with self.assertRaises(ValueError):
            self.act("pay", amount="100", reference="R")
        with self.assertRaises(ValueError):
            transition(
                self.o.pk,
                self.a,
                {"action": "credit", "version": "0", "reason": "bad"},
                {},
            )

    def test_revised_proof_reinspection(self):
        self.ready()
        self.act("make", qty=80)
        self.act("inspect", qty=80, failed=0)
        self.act("hold", reason="Changed logo")
        self.act("proof", {"proof": image()}, spec="new")
        with self.assertRaises(ValueError):
            self.act("release")
        self.act("approve", proof_id=self.l.proof.pk)
        self.act("release")
        self.assertEqual(self.l.pending, 80)
        self.assertEqual(self.l.packable, 0)
        self.assertEqual(Stock.objects.get().on_hand, 0)

    def test_access(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.get(f"/file/{self.o.pk}/logo/0/").status_code, 404)
        Grant.objects.create(user=self.other, brand=self.b, role="make")
        self.assertEqual(self.client.get("/staff/mg/make/").status_code, 403)
        self.assertEqual(self.client.get(self.url + "?role=finance").status_code, 403)
        self.assertNotContains(self.client.get(self.url + "?role=make"), self.u.email)
        self.assertEqual(
            self.client.post(
                self.url + "update/", {"role": "finance", "action": "pay", "version": 0}
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/export/cy/").status_code, 403)

    def test_every_department(self):
        self.ready()
        self.client.force_login(self.a)
        for r in ROLES:
            self.assertEqual(self.client.get("/staff/cy/" + r + "/").status_code, 200)
            self.assertEqual(self.client.get(self.url + "?role=" + r).status_code, 200)
        res = self.client.get(f"/document/{self.o.pk}/job/0/")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(b"".join(res.streaming_content).startswith(b"%PDF-"))
        self.client.force_login(self.u)
        self.assertContains(self.client.get(self.url), "Proof v1")

    def test_fixed_price_and_stock_lock(self):
        p = Product.objects.get(sku="mg-108")
        p.instant = True
        p.save()
        item = configure(p, dict(qty=2, colour="Forest", finish="Plain"))
        for sku in item["needs"]:
            Stock.objects.create(brand=p.brand, sku=sku, on_hand=2)
        o = checkout(self.u, p.brand, [item], dict(self.brief, mode="instant"), {})
        self.assertTrue(o.accepted and o.reserved and o.approved)
        with self.assertRaises(ValueError):
            checkout(self.other, p.brand, [item], dict(self.brief, mode="instant"), {})
        self.assertEqual(Order.objects.filter(brand=p.brand).count(), 1)

    def test_validation_and_snapshot(self):
        with self.assertRaises(ValueError):
            configure(self.p, dict(qty=2, colour="Navy", finish="Plain", size_M=1))
        with self.assertRaises(ValueError):
            clean_image(SimpleUploadedFile("x.png", b"<script>"))
        self.quote()
        self.p.price = 1
        self.p.save()
        self.assertEqual(self.o.total, 384000)
        with self.assertRaises(ValueError):
            checkout(self.u, self.b, [self.item], self.brief, {})

    def test_checkout_http(self):
        self.client.force_login(self.u)
        self.client.post("/product/" + str(self.p.pk) + "/", self.item["options"])
        self.client.get("/list/cy/")
        d = dict(self.brief, submission=self.client.session["submit_cy"])
        self.client.post("/checkout/cy/", d)
        self.client.post("/checkout/cy/", d)
        self.assertEqual(Order.objects.count(), 2)

    def test_email_registration(self):
        self.client.post("/register/", {"email": "new@example.org"})
        url = "/activate/" + mail.outbox[0].body.split("/activate/")[1]
        self.client.post(
            url,
            {
                "new_password1": "Long-demo-pass-924!",
                "new_password2": "Long-demo-pass-924!",
            },
        )
        self.assertTrue(User.objects.filter(username="new@example.org").exists())
        self.client.logout()
        self.client.post("/reset/", {"email": "new@example.org"})
        self.assertEqual(len(mail.outbox), 2)

    @override_settings(STAFF_MFA=True)
    def test_staff_mfa(self):
        import pyotp

        self.client.force_login(self.a)
        self.assertEqual(self.client.get("/staff/").url, "/mfa/")
        self.client.get("/mfa/")
        code = pyotp.TOTP(self.client.session["enrol"]).now()
        self.client.post("/mfa/", {"code": code})
        self.assertEqual(self.client.get("/staff/cy/sales/").status_code, 200)
