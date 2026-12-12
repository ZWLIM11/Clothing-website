import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

from .models import Notice

logger = logging.getLogger(__name__)


@transaction.atomic
def deliver_notice(pk):
    if not settings.EMAIL_DELIVERY_ENABLED:
        return
    notice = Notice.objects.select_for_update().get(pk=pk)
    if notice.sent or notice.attempts >= 8:
        return
    order = notice.event.order
    if not order.buyer.email:
        return
    notice.attempts += 1
    try:
        notice.sent = bool(
            send_mail(
                f"{order.brand} / {order.ref} update",
                f"Sign in to review your project update. {settings.SITE_URL}/order/{order.pk}/",
                None,
                [order.buyer.email],
            )
        )
    except Exception as exc:
        logger.warning("Notice %s failed (%s)", pk, type(exc).__name__)
    notice.save(update_fields=["sent", "attempts"])
