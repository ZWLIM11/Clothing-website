from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings

from .models import Product


class CatalogueTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed")

    def test_combined_filters_limit_results_to_the_requested_brand(self):
        response = self.client.get(
            "/shop/mg/",
            {
                "collection": "Onboarding",
                "finish": "Logo print",
                "budget": 50,
                "quantity": 12,
                "sort": "price-low",
            },
        )
        self.assertEqual(
            [p.sku for p in response.context["page"]],
            ["mg-107", "mg-105"],
        )
        self.assertContains(response, "2 products")

    def test_shortlist_stays_brand_scoped_and_compares_saved_products(self):
        one = Product.objects.get(sku="mg-105")
        two = Product.objects.get(sku="mg-108")
        unrelated = Product.objects.get(sku="cy-101")
        for product in (one, two):
            response = self.client.post(
                "/shortlist/mg/", {"product": product.pk, "action": "save"}
            )
            self.assertRedirects(response, "/shortlist/mg/")
        response = self.client.post(
            "/shortlist/mg/", {"product": unrelated.pk, "action": "save"}
        )
        self.assertEqual(response.status_code, 404)
        response = self.client.get("/shortlist/mg/", {"compare": [one.pk, two.pk]})
        self.assertContains(response, "Product comparison")
        self.assertEqual(response.context["comparison"], [one, two])
        self.assertContains(
            self.client.get("/shortlist/cy/"), "Your shortlist is empty"
        )

    @override_settings(EMAIL_DELIVERY_ENABLED=False)
    def test_registration_and_reset_are_clearly_paused_without_sending(self):
        for path in ("/register/", "/reset/"):
            self.assertContains(self.client.get(path), "Existing accounts can still sign in")
            response = self.client.post(path, {"email": "buyer@example.test"})
            self.assertContains(
                response, "Existing accounts can still sign in", status_code=503
            )
        self.assertEqual(mail.outbox, [])
        self.assertContains(self.client.get("/login/"), "Sign in")
        self.assertNotContains(self.client.get("/login/"), 'href="/register/"')
