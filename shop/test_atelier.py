from datetime import timedelta
from tempfile import TemporaryDirectory

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import Grant, Order, Product, Referral, SizeRound, Stock
from .tests import image
from .workflow import checkout, configure, transition


@override_settings(STAFF_MFA=False, EMAIL_DELIVERY_ENABLED=False)
class AtelierTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", verbosity=0)
        cls.p = Product.objects.get(sku="cy-101")
        cls.buyer = User.objects.create_user("sample-buyer")
        cls.staff = User.objects.create_superuser("sample-staff")
        cls.other = User.objects.create_user("another-buyer")
        cls.brief = dict(
            company="Sample",
            address="Test address",
            deadline=str(timezone.localdate() + timedelta(days=25)),
        )
        cls.opts = dict(qty=80, colour="Navy", finish="Embroidery", size_M=80)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=tmp.name))

    def order(self):
        self.o = checkout(
            self.buyer, self.p.brand, [configure(self.p, self.opts)], self.brief, {}
        )
        self.line = self.o.lines.get()
        self.url = f"/order/{self.o.pk}/"
        self.client.force_login(self.buyer)
        self.ops = Client()
        self.ops.force_login(self.staff)

    def act(self, user, action, files=None, **data):
        self.o = transition(
            self.o.pk,
            user,
            dict(
                action=action,
                line=str(self.line.pk),
                version=str(self.o.version),
                **data,
            ),
            files or {},
        )

    def accepted(self):
        self.order()
        self.act(
            self.staff,
            "quote",
            expiry=self.brief["deadline"],
            **{f"price_{self.line.pk}": "48.00"},
        )
        self.act(self.buyer, "accept", quote=str(self.o.quote.pk))

    def test_team_limits_revisions_and_owner_only_import(self):
        start = f"/product/{self.p.pk}/team/"
        self.assertEqual(self.client.post(start, {"target": "0"}).status_code, 400)
        response = self.client.post(start, {"target": "2"})
        c = SizeRound.objects.get()
        url = f"/sizes/{c.pk}/"
        manage = url + "manage/"
        self.assertRedirects(response, manage)
        self.assertNotIn("manage", self.client.get(manage, {"summary": "1"}).json())
        person = Client()
        self.assertEqual(person.get(manage).status_code, 404)
        self.assertEqual(person.post(manage, {"action": "close"}).status_code, 404)
        self.assertEqual(person.post(url, {"size": "invalid"}).status_code, 400)
        self.assertRedirects(person.post(url, {"size": "L"}), url)
        self.assertRedirects(Client().post(url, {"size": "M"}), url)
        self.assertEqual(Client().post(url, {"size": "M"}).status_code, 409)
        self.assertRedirects(person.post(url, {"size": "M"}), url)
        info = self.client.get(manage, {"summary": "1"}).json()
        self.assertEqual((info["received"], info["counts"]["M"]), (2, 2))
        product = f"/product/{self.p.pk}/?team={c.pk}"
        self.assertEqual(self.client.get(product).status_code, 404)
        self.client.post(manage, {"action": "close"})
        self.assertEqual(person.post(url, {"remove": "1"}).status_code, 409)
        self.assertEqual(person.get(product).status_code, 404)
        self.assertContains(self.client.get(product), 'name="size_M"')
        self.client.post(manage, {"action": "reopen"})
        self.assertRedirects(person.post(url, {"remove": "1"}), url)
        self.assertEqual(c.votes.count(), 1)
        self.client.post(manage, {"action": "delete"})
        self.assertEqual(person.get(url).status_code, 404)
        self.assertFalse(c.votes.exists())

    def test_account_owned_collection_expires(self):
        self.client.force_login(self.buyer)
        self.client.post(f"/product/{self.p.pk}/team/", {"target": 24})
        c = SizeRound.objects.get()
        path = f"/sizes/{c.pk}/"
        second = Client()
        second.force_login(self.buyer)
        self.assertEqual(second.get(path + "manage/").status_code, 200)
        c.expires = timezone.now() - timedelta(seconds=1)
        c.save()
        self.assertEqual(second.get(path + "manage/").status_code, 404)
        self.assertEqual(Client().post(path, {"size": "M"}).status_code, 404)

    def test_design_survives_checkout_and_requires_quote(self):
        data = dict(
            self.opts,
            lettering="Hotel",
            weave="Twill",
            sleeve="Long",
            scale="128",
            angle="-25",
            pack="Individual wrap",
            sample_request="yes",
        )
        item = configure(self.p, data)
        order = checkout(self.buyer, self.p.brand, [item], self.brief, {})
        line = order.lines.get()
        self.assertEqual(line.estimate, configure(self.p, self.opts)["estimate"])
        self.assertIn("physical sample", line.spec)
        self.assertIn("Twill", line.spec)
        self.assertEqual(line.options["angle"], -25)
        for invalid in [
            dict(weave="invalid"),
            dict(angle=90),
            dict(pack="bad"),
            dict(scale=0),
        ]:
            with self.assertRaises(ValueError):
                configure(self.p, {**data, **invalid})
        self.p.instant = True
        self.p.save()
        plain = configure(self.p, dict(self.opts, finish="Plain", sample_request="yes"))
        with self.assertRaisesMessage(ValueError, "Direct orders"):
            checkout(
                self.buyer, self.p.brand, [plain], dict(self.brief, mode="instant"), {}
            )
        self.assertEqual(Order.objects.count(), 1)

    def test_dashboard_profit_excludes_tax(self):
        self.order()
        self.act(
            self.staff,
            "quote",
            expiry=self.brief["deadline"],
            cost="1920",
            tax="200",
            **{f"price_{self.line.pk}": "48.00"},
        )
        self.act(self.buyer, "accept", quote=str(self.o.quote.pk))
        for role in ("finance", "manager"):
            ctx = self.ops.get(f"/staff/cy/{role}/").context
            self.assertEqual(ctx["profit"], 192000)
            self.assertEqual(ctx["margin"], 50)

    def test_lanes_check_role_seller_and_version(self):
        self.order()
        move = self.url + "lead/"
        data = {"lane": "priority", "version": "0"}
        Grant.objects.create(user=self.other, brand_id="mg", role="sales")
        stranger = Client()
        stranger.force_login(self.other)
        self.assertEqual(stranger.post(move, data).status_code, 404)
        self.assertEqual(self.client.post(move, data).status_code, 404)
        self.assertEqual(self.ops.post(move, data).status_code, 302)
        self.ops.post(move, dict(data, lane="waiting"))
        self.o.refresh_from_db()
        self.assertEqual(
            (self.o.followup_lane, self.o.version, self.o.accepted),
            ("priority", 1, False),
        )
        self.assertContains(self.ops.get("/staff/cy/sales/"), 'data-lane="priority"')

    def test_artwork_review_pin_and_history(self):
        self.accepted()
        self.act(self.staff, "proof", {"proof": image()}, spec="White thread")
        proof = self.line.proofs.get()
        data = dict(
            proof_id=str(proof.pk), pin_x="34", pin_y="80", feedback="Move logo here"
        )
        with self.assertRaises(ValueError):
            self.act(self.buyer, "revise", **dict(data, pin_y="111"))
        self.act(self.buyer, "revise", **data)
        proof.refresh_from_db()
        self.assertEqual((proof.pin_x, proof.pin_y), (34, 80))
        self.assertContains(self.ops.get(self.url + "?role=art"), 'data-pin-x="34"')
        self.act(self.staff, "proof", {"proof": image()}, spec="Repositioned")
        self.assertContains(self.client.get(self.url), 'class="choose-proof"')

    def test_photos_tickets_and_progress_are_scoped(self):
        self.accepted()
        self.act(self.staff, "proof", {"proof": image()}, spec="White thread")
        self.act(self.buyer, "approve", proof_id=str(self.line.proofs.get().pk))
        self.act(self.staff, "pay", amount="1920", reference="deposit")
        self.act(
            self.staff,
            "purchase",
            stock=str(Stock.objects.get(brand=self.p.brand).pk),
            qty=80,
            supplier="Test",
            cost="810",
            eta=self.brief["deadline"],
        )
        self.act(self.staff, "receive", purchase=str(self.o.purchases.get().pk), qty=80)
        self.act(self.staff, "reserve")
        self.act(
            self.staff,
            "plan",
            slot="Monday",
            promised=self.brief["deadline"],
            sample="Approved",
        )
        self.act(self.staff, "release")
        code = self.url + f"code/{self.line.pk}/"
        self.assertEqual(self.client.get(code).status_code, 404)
        self.assertEqual(self.ops.get(code)["Content-Type"], "image/png")
        header = {"X-Progress-Version": str(self.o.version)}
        self.assertEqual(self.client.get(self.url, headers=header).status_code, 204)
        self.assertEqual(self.ops.get(self.url, headers=header).status_code, 404)
        self.act(self.staff, "make", qty="20")
        data = self.client.get(self.url, headers=header).json()
        self.assertEqual(data["checkpoints"][0], ["Made", 20, 80, 25])
        photos = self.url + "photos/"
        for role, caption in [("qc", "Private inspection"), ("make", "First batch")]:
            self.ops.post(
                photos,
                dict(
                    role=role,
                    version=self.o.version,
                    photo=image(),
                    caption=caption,
                    share="yes",
                ),
            )
            self.o.refresh_from_db()
        private = self.o.photos.get(role="qc")
        shared = self.o.photos.get(role="make")
        path = photos + f"{shared.pk}/"
        self.assertEqual(self.client.get(photos + f"{private.pk}/").status_code, 404)
        self.assertEqual(self.client.get(path).status_code, 200)
        stranger = Client()
        stranger.force_login(self.other)
        self.assertEqual(stranger.get(path).status_code, 404)
        self.assertEqual(stranger.get(self.url, headers=header).status_code, 404)
        self.assertNotContains(self.client.get(self.url), "Private inspection")
        self.ops.post(photos, dict(role="make", hide=shared.pk, version=self.o.version))
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertNotContains(self.client.get(self.url), "First batch")
        self.o.refresh_from_db()
        endpoint = self.url + "update/"
        inspect = dict(
            role="qc",
            action="inspect",
            line=self.line.pk,
            qty=20,
            failed=0,
            version=self.o.version,
        )
        self.ops.post(endpoint, inspect)
        self.line.refresh_from_db()
        self.assertEqual(self.line.pending, 20)
        self.ops.post(
            endpoint,
            dict(inspect, check_item="yes", check_finish="yes", check_packing="yes"),
        )
        self.line.refresh_from_db()
        self.assertEqual(self.line.passed, 20)
        self.o.refresh_from_db()
        ship = dict(
            role="ship",
            action="ship",
            line=self.line.pk,
            qty=20,
            tracking="Test package",
            version=self.o.version,
        )
        self.ops.post(endpoint, ship)
        self.ops.post(endpoint, dict(ship, packed=19))
        self.assertFalse(self.line.shipments.exists())
        self.ops.post(endpoint, dict(ship, packed=20))
        self.assertEqual(self.line.shipments.get().qty, 20)

    def test_finder_budget_sitemap_and_pilot_points(self):
        self.order()
        self.assertEqual(
            self.client.get("/lookbook/cy/?budget=1").context["matches"], []
        )
        matches = self.client.get("/lookbook/cy/?qty=80&finish=Embroidery").context[
            "matches"
        ]
        self.assertIn(self.p, [row[0] for row in matches])
        self.assertContains(self.client.get("/sitemap.xml"), "/lookbook/mg/")
        self.assertContains(
            self.client.get("/build-a-gift/?sleeve=hari-raya"),
            'data-sleeve="hari-raya"',
        )
        self.client.post("/referral/")
        ref = Referral.objects.get()
        path = f"/invite/cy/{ref.pk}/"
        self.client.get(path)
        self.assertNotIn("invite_cy", self.client.session)
        guest = Client()
        self.assertRedirects(guest.get(path), "/shop/cy/")
        self.assertEqual(guest.session["invite_cy"], str(ref.pk))
        self.assertNotIn("invite_mg", guest.session)
        Order.objects.filter(pk=self.o.pk).update(closed=True, source="Demo training")
        self.assertEqual(self.client.get("/projects/").context["points"], 0)
        Order.objects.filter(pk=self.o.pk).update(source="Website")
        self.assertEqual(self.client.get("/projects/").context["points"], 10)
        Order.objects.filter(pk=self.o.pk).update(buyer=self.other, referral=ref)
        self.assertEqual(self.client.get("/projects/").context["points"], 5)
