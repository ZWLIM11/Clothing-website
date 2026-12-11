from django.test import TestCase
from django.contrib.auth.models import User
from django.core.management import call_command
from django.utils import timezone
from .models import Brand, Product, Order
from .workflow import checkout, configure, transition


class CommercialTests(TestCase):
    def setUp(self):
        call_command("seed")
        self.b = Brand.objects.get(pk="mg")
        self.b.margin_floor = 30
        self.b.save()
        self.p = Product.objects.get(sku="mg-108")
        self.p.tiers = {"10": 6000}
        self.p.save()
        self.item = configure(
            self.p, dict(qty=10, colour="Forest", finish="Logo print")
        )
        self.assertEqual(self.item["estimate"], 6000)
        self.u = User.objects.create_user("buyer")
        self.s = User.objects.create_superuser("sales")
        self.m = User.objects.create_superuser("manager")
        self.d = dict(
            company="Example",
            address="Example address",
            deadline=str(timezone.localdate()),
        )
        self.o = checkout(self.u, self.b, [self.item], self.d, {})

    def test_margin_review(self):
        o = self.o
        l = o.lines.get()
        o = transition(
            o.pk,
            self.s,
            dict(
                action="quote",
                version=0,
                cost="590",
                expiry=self.d["deadline"],
                **{"price_" + str(l.pk): "60"},
            ),
            {},
        )
        self.assertFalse(o.quote.reviewed)
        self.assertIn("manager", o.tasks)
        self.client.force_login(self.u)
        self.assertEqual(
            self.client.get(f"/document/{o.pk}/quote/{o.quote.pk}/").status_code, 404
        )
        with self.assertRaises(ValueError):
            transition(
                o.pk, self.s, dict(action="review", version=1, reason="exception"), {}
            )
        o = transition(
            o.pk, self.m, dict(action="review", version=1, reason="Contract price"), {}
        )
        o = transition(
            o.pk, self.u, dict(action="accept", version=2, quote=str(o.quote.pk)), {}
        )
        self.assertTrue(o.accepted)

    def test_project_consent(self):
        d = dict(self.d, related=str(self.o.pk))
        with self.assertRaises(ValueError):
            checkout(self.u, self.b, [self.item], d, {})
        o = checkout(self.u, self.b, [self.item], dict(d, link_consent="yes"), {})
        self.assertEqual(o.project, self.o.project)
        with self.assertRaises(ValueError):
            checkout(self.m, self.b, [self.item], dict(d, link_consent="yes"), {})
