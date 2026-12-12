from datetime import timedelta

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import (
    Expense,
    Event,
    Grant,
    Handoff,
    LeaveRequest,
    Order,
    Product,
    Shift,
    Stock,
)
from .workflow import checkout, configure, transition


@override_settings(STAFF_MFA=False, EMAIL_DELIVERY_ENABLED=False)
class CollectionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", verbosity=0)
        cls.today = timezone.localdate()
        cls.worker = User.objects.create_user("worker")
        cls.manager = User.objects.create_user("manager")
        cls.finance = User.objects.create_user("finance")
        cls.buyer = User.objects.create_user("customer")
        for user, role in [
            (cls.worker, "make"),
            (cls.manager, "manager"),
            (cls.finance, "finance"),
        ]:
            Grant.objects.create(user=user, brand_id="cy", role=role)
        cls.path = "/staff/cy/team/"

    def test_practice_read_only_and_scoped(self):
        path = "/staff/cy/training/"
        self.assertEqual(self.client.get(path).status_code, 302)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(path).status_code, 403)
        self.client.force_login(self.worker)
        self.assertEqual(self.client.get("/staff/mg/training/").status_code, 403)
        page = self.client.get(path)
        self.assertContains(page, "training.js")
        self.assertNotContains(page, "live.js")
        self.assertEqual(self.client.post(path, {"action": "quote"}).status_code, 405)
        for model in (Event, Order, Stock, Handoff, Shift):
            self.assertEqual(model.objects.count(), 0)
        self.assertContains(self.client.get("/staff/cy/make/"), "Practise an order")

    def test_shift_and_leave_access(self):
        self.client.force_login(self.worker)
        self.assertEqual(self.client.get("/staff/mg/team/").status_code, 403)
        self.client.post(self.path, {"action": "start"})
        self.client.post(self.path, {"action": "start"})
        self.assertEqual(Shift.objects.count(), 1)
        self.assertContains(self.client.get(self.path), "End shift")
        self.client.post(self.path, {"action": "stop"})
        self.assertIsNotNone(Shift.objects.get().finished)
        request = dict(
            action="leave", start=self.today, end=self.today + timedelta(days=1)
        )
        self.client.post(self.path, request)
        self.client.post(self.path, request)
        leave = LeaveRequest.objects.get()
        self.assertEqual(
            self.client.post(
                self.path, dict(action="Approved", entry=leave.pk)
            ).status_code,
            403,
        )
        self.client.force_login(self.finance)
        self.assertNotContains(self.client.get(self.path), "worker")
        self.client.force_login(self.manager)
        self.client.post(self.path, request)
        mine = LeaveRequest.objects.get(user=self.manager)
        self.assertEqual(
            self.client.post(
                self.path, dict(action="Approved", entry=mine.pk)
            ).status_code,
            403,
        )
        self.client.post(self.path, dict(action="Approved", entry=leave.pk))
        self.client.post(self.path, dict(action="Declined", entry=leave.pk))
        leave.refresh_from_db()
        self.assertEqual(leave.status, "Approved")
        self.assertEqual(leave.reviewer, self.manager)

    def test_expense_permissions_and_atomic_import(self):
        self.client.force_login(self.worker)
        self.assertEqual(self.client.get(self.path + "?download=all").status_code, 403)
        data = dict(
            action="record",
            reference="r-01",
            amount_rm="19.25",
            category="Materials",
            date=self.today,
        )
        self.assertEqual(self.client.post(self.path, data).status_code, 403)
        self.client.force_login(self.finance)
        self.client.post(self.path, data)
        self.assertEqual(Expense.objects.get().amount, 1925)
        header = "date,reference,category,amount_rm\n"

        def upload(*refs):
            csv = header + "".join(
                f"{self.today},{ref},Freight,15.00\n" for ref in refs
            )
            self.client.post(
                self.path,
                dict(
                    action="import", file=SimpleUploadedFile("test.csv", csv.encode())
                ),
            )

        upload("R-02", "R-01")
        upload("=SUM(1)")
        self.assertEqual(Expense.objects.count(), 1)
        upload("R-02", "R-03")
        self.assertContains(
            self.client.get(self.path + "?download=all"), "R-03,Freight,15.00"
        )
        self.assertEqual(self.client.get(self.path).context["month_total"], 4925)

    def test_gift_ribbon_use_cases_and_recently_seen(self):
        p = Product.objects.get(sku="mg-105")
        self.client.get(f"/product/{p.pk}/")
        self.assertContains(self.client.get("/shop/mg/"), "Recently viewed")
        posted = {
            "ribbon": "Champagne",
            "qty": 50,
            "budget": 500,
            "product": p.pk,
            f"colour_{p.pk}": p.colours.split(",")[0],
            f"finish_{p.pk}": "Plain",
        }
        self.client.post("/build-a-gift/", dict(posted, ribbon="unknown"))
        self.assertNotIn("cart_mg", self.client.session)
        self.client.post("/build-a-gift/", posted)
        self.assertIn("Ribbon · Champagne", self.client.session["brief_mg"])
        self.assertNotContains(self.client.get("/shop/cy/"), 'class="recent-row"')

    def test_role_answers_and_scheduling(self):
        admin = User.objects.create_superuser("operator")
        p = Product.objects.get(sku="cy-101")
        item = configure(p, dict(qty=72, colour="Navy", finish="Embroidery", size_M=72))
        due = str(self.today + timedelta(days=4))
        o = checkout(
            self.buyer,
            p.brand,
            [item],
            dict(deadline=due, company="Hotel test", address="Sample"),
            {},
        )
        line = o.lines.get()
        o = transition(
            o.pk,
            admin,
            dict(
                version=0,
                action="quote",
                expiry=due,
                cost="1000",
                **{f"price_{line.pk}": "50.00"},
            ),
            {},
        )
        o = transition(
            o.pk,
            self.buyer,
            dict(version=o.version, action="accept", quote=str(o.quote.pk)),
            {},
        )
        self.client.force_login(admin)
        self.assertContains(self.client.get("/staff/cy/stock/"), "72 short")
        self.assertContains(
            self.client.get("/staff/cy/manager/"), "Which balances are open?"
        )
        # A global manager's inbox still shows handoffs when the worklist is filtered.
        for path in ("/staff/cy/manager/?q=elsewhere", "/staff/mg/manager/"):
            self.assertNotIn("Hotel test", str(self.client.get(path).context["advice"]))
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get("/staff/mg/manager/").status_code, 403)
        self.client.force_login(admin)
        self.assertContains(self.client.get("/staff/cy/plan/"), f'data-plan="{o.pk}"')
        form = dict(
            action="plan",
            role="plan",
            version=o.version,
            promised=due,
            slot="Workshop A",
            sample="Sample 14",
        )
        self.client.post(f"/order/{o.pk}/update/", form)
        o.refresh_from_db()
        self.assertEqual(o.slot, "Workshop A")
        self.assertFalse(o.released)
        self.client.force_login(self.worker)
        self.assertNotContains(
            self.client.get("/staff/cy/make/"), "Which balances are open?"
        )

    def test_brand_publication_requires_seller_catalogue_access(self):
        page = "/staff/cy/campaign/"
        data = dict(
            headline="Custom hotel shirts",
            subheading="By your team",
            introduction="Try our preview.",
            accent="sage",
        )
        self.client.force_login(self.worker)
        self.assertEqual(self.client.post(page, data).status_code, 403)
        Grant.objects.create(user=self.worker, brand_id="cy", role="catalog")
        self.assertContains(self.client.get(page), "Search readiness")
        self.assertEqual(self.client.post("/staff/mg/campaign/", data).status_code, 403)
        self.assertEqual(
            self.client.post(page, dict(data, accent="invalid")).status_code, 200
        )
        self.assertNotContains(self.client.get("/shop/cy/"), "Custom hotel shirts")
        self.assertRedirects(self.client.post(page, data), page)
        self.assertContains(self.client.get("/shop/cy/"), "Custom hotel shirts")
        self.assertNotContains(self.client.get("/shop/mg/"), "Custom hotel shirts")

    def test_authenticated_password_change_without_email(self):
        path = "/account/change-password/"
        self.assertEqual(self.client.get(path).status_code, 302)
        self.worker.set_password("Original-secret-244")
        self.worker.save()
        self.client.force_login(self.worker)
        params = dict(
            old_password="wrong",
            new_password1="Shop-demo-replacement-2549",
            new_password2="Shop-demo-replacement-2549",
        )
        self.assertEqual(self.client.post(path, params).status_code, 200)
        params["old_password"] = "Original-secret-244"
        self.assertRedirects(
            self.client.post(path, params), "/account/password-updated/"
        )
        self.worker.refresh_from_db()
        self.assertTrue(self.worker.check_password(params["new_password1"]))
