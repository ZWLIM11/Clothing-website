from django.core.management.base import BaseCommand
from django.core.mail import send_mail
from django.conf import settings
from django.db import transaction
from shop.models import Notice


class Command(BaseCommand):
    help = "Deliver queued project changes. Run periodically with one worker."

    def handle(self, **opts):
        for pk in list(
            Notice.objects.filter(sent=False, attempts__lt=8)
            .order_by("pk")
            .values_list("pk", flat=True)[:100]
        ):
            with transaction.atomic():
                n = Notice.objects.select_for_update().get(pk=pk)
                if n.sent:
                    continue
                o = n.event.order
                n.attempts += 1
                try:
                    n.sent = bool(
                        send_mail(
                            str(o.brand) + " / " + o.ref + " update",
                            "Your project has an update. Sign in to review it. "
                            + settings.SITE_URL
                            + "/order/"
                            + str(o.pk)
                            + "/",
                            None,
                            [o.buyer.email],
                        )
                    )
                except Exception as exc:
                    self.stderr.write(f"Notice {pk} failed ({type(exc).__name__})")
                n.save()
