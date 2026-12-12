from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from .models import (
    Brand,
    Event,
    Grant,
    Line,
    Order,
    Payment,
    Product,
    Proof,
    Purchase,
    Quote,
    ROLES,
    Shipment,
    Stock,
    User,
)


@override_settings(STAFF_MFA=False)
class DepartmentDashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.today = timezone.localdate()
        cls.brand = Brand.objects.create(code="cy", seller="Uniform")
        cls.other = Brand.objects.create(code="mg", seller="Gift")
        cls.staff = User.objects.create_superuser("operator")
        cls.buyer = User.objects.create_user("customer")
        cls.product = Product.objects.create(brand=cls.brand, name="Polo", sku="blue", price=2000)
        cls.order = Order.objects.create(
            brand=cls.brand,
            buyer=cls.buyer,
            company="Hotel",
            source="Training",
            deadline=cls.today,
            accepted=True,
            released=True,
            reserved=True,
            sample="OK",
            slot="AM",
            promised=cls.today,
        )
        cls.quote = Quote.objects.create(
            order=cls.order,
            amount=120000,
            deposit=60000,
            expiry=cls.today,
            revision=1,
            snapshot={"extras": {"tax": 0}},
        )
        Payment.objects.create(order=cls.order, reference="Deposit", amount=60000)
        cls.line = Line.objects.create(
            product=cls.product,
            name="Blue polo",
            order=cls.order,
            qty=60,
            estimate=2000,
            needs={"blue / M": 60},
            made=48,
            passed=42,
            failed=6,
        )
        Proof.objects.create(line=cls.line, revision=1, status="approved", image="example.png")

    def setUp(self):
        self.client.force_login(self.staff)

    def desk(self, role, **params):
        response = self.client.get(f"/staff/cy/{role}/", params)
        self.assertEqual(response.status_code, 200)
        return response.context

    def values(self, role, **params):
        return {key: seg.value for key, seg in self.desk(role, **params)["board"].segments.items()}

    def test_quantity_conservation_and_holds(self):
        self.assertEqual(self.desk("make")["board"].rate, 80)
        self.assertEqual(self.values("make"), dict(remaining=12, failed=6, pending=0, passed=42))
        qc = self.desk("qc", focus="failed")
        self.assertEqual(qc["board"].total, 48)
        self.assertEqual(qc["board"].selected.percent, 12.5)
        self.assertEqual(qc["visible_count"], 1)
        self.assertEqual(self.desk("qc", focus="pending")["visible_count"], 0)
        Shipment.objects.create(line=self.line, qty=11, tracking="SHIP")
        Shipment.objects.create(line=self.line, qty=7, tracking="DONE", received=True)
        self.assertEqual(self.values("ship"), dict(waiting=18, packable=24, transit=11, delivered=7))
        self.assertEqual(self.desk("care", focus="evidence")["visible_count"], 1)
        Order.objects.update(hold=True)
        for role in ("make", "qc", "ship"):
            self.assertEqual(self.desk(role)["board"].total, 0)
            self.assertEqual(self.desk(role, focus="paused")["visible_count"], 1)
        self.assertEqual(self.values("plan")["hold"], 1)

    def test_latest_proof_and_order_distinctness(self):
        Order.objects.update(hold=True)
        Proof.objects.create(line=self.line, revision=2, status="changes requested", image="new.png")
        Line.objects.create(
            product=self.product, order=self.order, name="Polo", qty=5, estimate=2000, needs={}
        )
        self.assertEqual(self.values("art"), dict(changes=1, missing=1, review=0, approved=0))
        self.assertEqual(self.desk("art", focus="designtodo")["visible_count"], 1)
        self.assertEqual(self.desk("plan", focus="gate-art")["visible_count"], 1)

    def test_net_deposit_and_credit(self):
        Payment.objects.create(order=self.order, reference="Adjustment", amount=-10000)
        self.assertEqual(self.values("finance"), dict(deposit=10000, balance=60000, received=50000))
        received = self.desk("finance", focus="received")["board"].selected
        self.assertEqual(received.items[0]["badge"], "RM 500.00")
        Order.objects.update(credit=True)
        self.assertEqual(self.values("finance"), dict(deposit=0, balance=70000, received=50000))
        Order.objects.update(cancelled=True)
        self.assertEqual(self.desk("finance")["board"].total, 0)

    def test_partial_receipts_and_no_dashboard_writes(self):
        Order.objects.update(reserved=False, released=False)
        self.assertEqual(self.values("buy")["source"], 60)
        self.assertEqual(Stock.objects.count(), 0)
        stock = Stock.objects.create(brand=self.brand, sku="blue / M", on_hand=24, reserved=4)
        Purchase.objects.create(
            order=self.order,
            stock=stock,
            qty=40,
            received=10,
            cancelled_qty=5,
            eta=self.today - timedelta(days=1),
            supplier="Mill",
            cost=20000,
        )
        self.assertEqual(self.values("buy"), dict(source=15, latepo=25, incoming=0, received=10))
        self.assertEqual(self.desk("stock", focus="partialpo")["visible_count"], 1)
        self.assertEqual(self.values("stock"), dict(short=1, ready=0, reserved=0))
        self.assertEqual(self.desk("plan", focus="gate-stock")["visible_count"], 1)

    def test_sales_scoping_and_department_permissions(self):
        Order.objects.create(
            brand=self.brand,
            buyer=self.buyer,
            company="Second",
            deadline=self.today,
            next_followup=self.today,
        )
        Order.objects.create(brand=self.other, buyer=self.buyer, company="Other", deadline=self.today)
        self.assertEqual(self.desk("sales", focus="followups")["visible_count"], 1)
        self.assertEqual(self.desk("sales", source="Training")["board"].total, 1)
        self.assertEqual(self.desk("sales", q="second")["board"].segments["new"].value, 1)
        self.assertEqual(self.desk("sales", focus="invalid")["visible_count"], 2)
        operator = User.objects.create_user("maker")
        Grant.objects.create(user=operator, brand=self.brand, role="make")
        self.client.force_login(operator)
        response = self.client.get("/staff/cy/make/")
        self.assertNotContains(response, "RM 1,200")
        self.assertNotContains(response, "/staff/cy/qc/")
        self.assertEqual(self.client.get("/staff/cy/finance/").status_code, 403)
        self.assertEqual(self.client.get("/staff/mg/make/").status_code, 403)

    def test_catalogue_and_audit_scope(self):
        Product.objects.create(brand=self.other, sku="gift", price=200)
        self.assertEqual(self.desk("catalog")["board"].total, 1)
        self.assertEqual(len(self.desk("catalog", focus="hidden")["products"]), 0)
        for brand in (self.brand, self.other):
            Event.objects.create(brand=brand, actor=self.staff, role="sales", action="Quote")
        self.assertEqual(self.desk("audit")["board"].total, 1)
        self.assertEqual(len(self.desk("audit", focus=self.today.isoformat())["audit"]), 1)

    def test_empty_boards(self):
        self.client.logout()
        self.assertEqual(self.client.get("/staff/mg/make/").status_code, 302)
        self.client.force_login(self.staff)
        for role in ROLES:
            res = self.client.get(f"/staff/mg/{role}/")
            self.assertEqual(res.context["board"].total, 0, role)
            self.assertContains(res, "data-board")
