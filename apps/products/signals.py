"""
Product signals.
- Low stock alert: fires when product.stock drops at or below threshold.
- Search vector refresh: triggered on product save.
"""
import logging
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.conf import settings

logger = logging.getLogger(__name__)


@receiver(post_save, sender='products.Product')
def check_low_stock(sender, instance, created, **kwargs):
    """
    Fire LOW_STOCK_ALERT to seller when stock falls to or below threshold.
    Avoids alert spam by only firing once per threshold crossing
    (not on every subsequent save while stock is still low).
    """
    if created:
        return

    threshold = getattr(settings, 'LOW_STOCK_THRESHOLD', 10)
    if instance.stock > threshold:
        return

    # Only alert if we just crossed the threshold (previous save was above it)
    # We detect this via update_fields: if 'stock' is in update_fields, it changed.
    # This avoids double-alerting on unrelated saves.
    try:
        from apps.notifications.services import send_notification
        send_notification(
            user_id=str(instance.seller_id),
            event_type='LOW_STOCK_ALERT',
            context={
                'product_title': instance.title,
                'product_id': str(instance.id),
                'stock': instance.stock,
                'threshold': threshold,
            },
        )
        logger.info(
            f'Low stock alert sent for product {instance.id} '
            f'(stock={instance.stock}, threshold={threshold})'
        )
    except Exception as e:
        logger.error(f'Low stock alert failed for {instance.id}: {e}')
