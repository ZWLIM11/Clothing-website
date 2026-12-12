from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from .models import Brand, Grant, Order, Product
from .workflow import checkout, configure


class StudioWorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed")
        cls.buyer = get_user_model().objects.create_user("buyer@example.test")
        cls.operator = get_user_model().objects.create_user("maker@example.test")
        cls.brand = Brand.objects.get(pk="cy")
        Grant.objects.create(user=cls.operator, brand=cls.brand, role="make")

    def test_brief_can_be_downloaded_saved_and_cleared_without_buyer_login(self):
        url = "/brief/cy/"
        self.assertContains(self.client.get(url + "?finish=Embroidery"), "Kuantan branch")
        data = {
            "item": "Chef uniform",
            "quantity": 45,
            "finish": "Embroidery",
            "deadline": timezone.localdate().isoformat(),
            "details": "Working on a kitchen team rollout",
        }
        download = self.client.post(url, {**data, "action": "download"})
        self.assertIn("attachment", download.headers["Content-Disposition"])
        self.assertContains(download, "Estimated quantity: 45")
        response = self.client.post(url, {**data, "action": "save"}, follow=True)
        self.assertContains(response, "Saved project brief")
        self.assertContains(response, "Chef uniform")
        self.assertNotContains(self.client.get("/list/mg/"), "Chef uniform")
        self.assertNotContains(
            self.client.post("/list/cy/", {"clear_brief": "1"}, follow=True),
            "Chef uniform",
        )

    def test_production_counts_released_units_and_respects_seller_access(self):
        p = Product.objects.get(sku="cy-101")
        item = configure(p, {"qty": 30, "colour": "Navy", "finish": "Embroidery", "size_M": 30})
        due = timezone.localdate() + timedelta(days=4)
        order = checkout(
            self.buyer,
            self.brand,
            [item],
            {"company": "Test Kitchens", "address": "Test delivery address", "deadline": due.isoformat()},
            {},
        )
        Order.objects.filter(pk=order.pk).update(accepted=True, released=True, plain=True, credit=True)
        order.lines.update(made=14, failed=4, pending=6, passed=4)
        self.client.force_login(self.operator)
        response = self.client.get("/staff/cy/make/?show=soon")
        self.assertContains(response, "Test Kitchens")
        self.assertEqual(
            response.context["production_totals"],
            (("Units to make", 16), ("Units in rework", 4), ("Units awaiting inspection", 6)),
        )
        self.assertEqual(self.client.get("/staff/mg/make/").status_code, 403)
