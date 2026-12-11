from django.core.management.base import BaseCommand
from shop.models import Notice
from shop.notifications import deliver_notice


class Command(BaseCommand):
    help = "Deliver queued project changes. Run periodically with one worker."

    def handle(self, **opts):
        for pk in list(
            Notice.objects.filter(sent=False, attempts__lt=8)
            .order_by("pk")
            .values_list("pk", flat=True)[:100]
        ):
            deliver_notice(pk)
