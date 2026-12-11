"""Exercise actual database row locking for competing fixed-price purchases."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import close_old_connections, connection, connections
from django.test import TransactionTestCase
from django.utils import timezone
from .models import Order, Product, Stock
from .workflow import checkout, configure


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL row locks")
class ReservationConcurrencyTests(TransactionTestCase):
    def test_only_one_buyer_can_claim_the_last_units(self):
        call_command("seed")
        product = Product.objects.get(sku="mg-105")
        product.instant = True
        product.save()
        item = configure(product, {"qty": 3, "colour": "Sage", "finish": "Plain"})
        Stock.objects.create(
            brand=product.brand, sku=next(iter(item["needs"])), on_hand=3
        )
        ids = [User.objects.create_user("buyer" + str(i)).pk for i in range(2)]
        gate = Barrier(2, timeout=15)

        def purchase(user_id):
            close_old_connections()
            try:
                user = User.objects.get(pk=user_id)
                gate.wait()
                checkout(
                    user,
                    product.brand,
                    [item],
                    {
                        "mode": "instant",
                        "company": "Test",
                        "address": "Test address",
                        "deadline": timezone.localdate().isoformat(),
                    },
                    {},
                )
                return True
            except ValueError as err:
                if "Receive missing stock" not in str(err):
                    raise
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(purchase, ids))
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(Stock.objects.get().reserved, 3)
