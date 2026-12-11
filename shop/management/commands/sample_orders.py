from datetime import timedelta
from pathlib import Path
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from shop.workflow import *


class Command(BaseCommand):
    help = "Add two fictional local training orders without overwriting existing work"

    def handle(self, **opts):
        if (
            not settings.DEBUG
            or settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3"
        ):
            raise CommandError("Local SQLite only")
        buyer = User.objects.filter(username="buyer").first()
        staff = User.objects.filter(username="operator", is_superuser=True).first()
        if not buyer or not staff:
            raise CommandError("Run seed and local_accounts first.")
        due = str(timezone.localdate() + timedelta(days=25))
        for sku, company in [
            ("cy-101", "Meranti Hotels · training"),
            ("mg-108", "Studio Reka · training"),
        ]:
            if Order.objects.filter(company=company, buyer=buyer).exists():
                continue
            p = Product.objects.get(sku=sku)
            g = p.brand_id == "mg"
            item = configure(
                p,
                dict(
                    qty=60 if g else 80,
                    colour="Forest" if g else "Navy",
                    finish="Logo print" if g else "Embroidery",
                    size_M=40,
                    size_L=40,
                ),
            )
            with transaction.atomic():
                o = checkout(
                    buyer,
                    p.brand,
                    [item],
                    dict(
                        company=company,
                        address="Training address, Kuala Lumpur",
                        deadline=due,
                        brief="Sample project for internal review.",
                    ),
                    {},
                )
                if not g:
                    l = o.lines.get()
                    o = transition(
                        o.pk,
                        staff,
                        dict(
                            action="quote",
                            version=0,
                            expiry=due,
                            cost="1500",
                            **{"price_" + str(l.pk): "48"}
                        ),
                        {},
                    )
                    o = transition(
                        o.pk,
                        buyer,
                        dict(action="accept", version=1, quote=str(o.quote.pk)),
                        {},
                    )
                    f = SimpleUploadedFile(
                        "concept.jpg",
                        (
                            Path(settings.BASE_DIR) / "shop/static/item0.jpg"
                        ).read_bytes(),
                        "image/jpeg",
                    )
                    transition(
                        o.pk,
                        staff,
                        dict(
                            action="proof",
                            version=2,
                            line=l.pk,
                            spec="Training proof · left chest, white thread, 75 mm",
                        ),
                        {"proof": f},
                    )
                self.stdout.write("Created " + o.ref)
