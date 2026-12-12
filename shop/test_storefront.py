from datetime import timedelta
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .marketing import LANDINGS
from .models import (
    CustomerReview,
    Grant,
    Handoff,
    Notice,
    Order,
    Product,
    ProjectStory,
    Shipment,
    User,
)
from .tests import image


@override_settings(
    STAFF_MFA=False,
    EMAIL_DELIVERY_ENABLED=False,
    GA_MEASUREMENT_ID="",
    SEARCH_CONSOLE_TOKEN="",
)
class StorefrontTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", verbosity=0)
        cls.product = Product.objects.get(sku="mg-105")
        cls.buyer = User.objects.create_user(
            "buyer@example.test", email="buyer@example.test"
        )
        cls.staff = User.objects.create_user("coordinator")
        Grant.objects.create(user=cls.staff, brand_id="mg", role="sales")
        cls.editor = User.objects.create_user("publisher")
        Grant.objects.create(user=cls.editor, brand_id="mg", role="catalog")

    def add_item(self):
        self.assertRedirects(
            self.client.post(
                f"/product/{self.product.pk}/",
                dict(qty=50, colour="Sage", finish="Logo print", lettering="ACME"),
            ),
            "/list/mg/",
        )
        return dict(
            submission=self.client.session["submit_mg"],
            phone="0123456789",
            name="Example",
            company="Sample company",
            address="Cheras 43200",
            email=self.buyer.email,
            deadline=timezone.localdate() + timedelta(days=28),
            consent="on",
        )

    def test_guest_request_routes_to_sales_and_cannot_be_replayed(self):
        data = self.add_item()
        response = self.client.post("/guest/mg/", data, follow=True)
        order = Order.objects.get()
        self.assertContains(response, order.ref)
        self.assertNotContains(response, data["phone"])
        self.assertEqual(order.source, "Guest website")
        self.assertIn("ACME", order.lines.get().spec)
        self.assertFalse(order.buyer.is_active)
        self.assertFalse(order.buyer.has_usable_password())
        self.assertFalse(Notice.objects.exists())
        self.assertTrue(
            Handoff.objects.filter(event__order=order, team="sales").exists()
        )
        self.assertEqual(Client().get("/received/mg/").status_code, 404)
        self.client.post("/guest/mg/", data)
        self.assertEqual(Order.objects.count(), 1)
        self.client.force_login(self.editor)
        url = f"/guest/link/{order.pk}/"
        self.assertEqual(self.client.post(url, {"confirmed": "yes"}).status_code, 403)
        self.client.force_login(self.staff)
        self.assertContains(
            self.client.get(f"/order/{order.pk}/?role=sales"), data["phone"]
        )
        self.client.post(url)
        order.refresh_from_db()
        self.assertNotEqual(order.buyer, self.buyer)
        self.client.post(url, {"confirmed": "yes"})
        order.refresh_from_db()
        self.assertEqual(order.buyer, self.buyer)

    def test_guest_requires_consent_and_revalidates_price(self):
        data = self.add_item()
        self.assertEqual(
            self.client.post("/guest/mg/", dict(data, consent="")).status_code, 400
        )
        before = User.objects.count()
        Product.objects.filter(pk=self.product.pk).update(
            price=self.product.price + 100
        )
        self.assertEqual(self.client.post("/guest/mg/", data).status_code, 400)
        self.assertEqual(User.objects.count(), before)
        self.assertFalse(Order.objects.exists())

    def test_kit_uses_volume_price_and_guards_budget(self):
        p = self.product
        p.tiers = {"50": 1900}
        p.save()
        payload = {
            "qty": 49,
            "budget": 19,
            "product": [p.pk],
            f"colour_{p.pk}": "Sage",
            f"finish_{p.pk}": "Logo print",
            "message": "Welcome!",
        }
        self.client.post("/build-a-gift/", payload)
        self.assertFalse(self.client.session.get("cart_mg"))
        self.client.post("/build-a-gift/", dict(payload, qty=50, product=[p.pk, p.pk]))
        self.assertFalse(self.client.session.get("cart_mg"))
        self.assertRedirects(
            self.client.post("/build-a-gift/", dict(payload, qty=50)), "/list/mg/"
        )
        self.assertEqual(self.client.session["cart_mg"][0]["estimate"], 1900)
        self.assertIn("Welcome!", self.client.session["brief_mg"])

    def test_publication_needs_customer_consent_fulfilment_and_moderation(self):
        self.client.post("/guest/mg/", self.add_item())
        o = Order.objects.get()
        o.buyer, o.closed = self.buyer, True
        o.save()
        self.client.force_login(self.buyer)
        url = f"/review/{o.pk}/"
        review = dict(rating=4, review="Private feedback", consent="yes")
        self.client.post(url, review)
        self.assertFalse(CustomerReview.objects.exists())
        line = o.lines.get()
        Shipment.objects.create(
            line=line, qty=line.qty, received=True, tracking="sample"
        )
        self.client.post(url, dict(review, consent=""))
        self.assertFalse(CustomerReview.objects.exists())
        self.client.post(url, review)
        entry = CustomerReview.objects.get()
        self.assertNotContains(self.client.get("/portfolio/mg/"), entry.body)
        edit = "/staff/mg/editorial/"
        self.assertEqual(self.client.get(edit).status_code, 403)
        self.client.force_login(self.editor)
        self.assertContains(self.client.get(edit), entry.body)
        payload = dict(
            action="approve", order=o.pk, review=entry.pk, rating=4, original="Stale"
        )
        self.client.post(edit, payload)
        self.assertNotContains(self.client.get("/portfolio/mg/"), entry.body)
        self.client.post(edit, dict(payload, original=entry.body))
        self.assertContains(self.client.get("/portfolio/mg/"), entry.body)
        self.assertNotContains(self.client.get("/portfolio/cy/"), entry.body)
        story = dict(
            action="publish",
            headline="A sample set",
            industry="Hotel",
            summary="Approved photo",
            order=o.pk,
        )
        self.client.post(edit, dict(story, picture=image()))
        self.assertFalse(ProjectStory.objects.exists())
        with TemporaryDirectory() as folder, self.settings(MEDIA_ROOT=folder):
            self.client.post(edit, dict(story, picture=image(), consent="yes"))
            photo = f"/story/{ProjectStory.objects.get().pk}/photo/"
            self.assertEqual(Client().get(photo).status_code, 200)
            self.client.post(edit, dict(action="hide", order=o.pk))
            self.assertEqual(Client().get(photo).status_code, 404)
        self.client.force_login(self.buyer)
        self.client.post(url, {"withdraw": "yes"})
        self.assertFalse(CustomerReview.objects.exists())

    def test_languages_shop_pages_and_opt_in_integrations(self):
        response = self.client.get("/shop/cy/")
        self.assertContains(response, 'rel="canonical"')
        self.assertNotContains(response, "data-ga=")
        self.assertNotContains(response, "google-site-verification")
        self.assertContains(response, "Illustrative animation")
        self.assertRedirects(
            self.client.post("/language/", dict(language="zh", next="//example.com")),
            "/",
        )
        self.assertContains(self.client.get("/shop/mg/"), "搭配礼盒")
        self.assertContains(self.client.get("/brief/cy/"), "刺绣")
        site = self.client.get("/sitemap.xml")
        for code, rows in LANDINGS.items():
            for slug in rows:
                path = f"/shop/{code}/collections/{slug}/"
                self.assertContains(site, path)
                self.assertContains(self.client.get(path), "product-card")
        with self.settings(
            GA_MEASUREMENT_ID="G-ABC12345", SEARCH_CONSOLE_TOKEN="test_site_key"
        ):
            page = self.client.get("/shop/mg/")
            self.assertContains(page, 'data-ga="G-ABC12345"')
            self.assertContains(page, 'content="test_site_key"')
            self.assertNotContains(page, 'src="https://www.googletagmanager.com')
            self.assertNotContains(self.client.get("/list/mg/"), "data-ga=")
            self.client.force_login(self.staff)
            self.assertNotContains(self.client.get("/shop/mg/"), "data-ga=")
