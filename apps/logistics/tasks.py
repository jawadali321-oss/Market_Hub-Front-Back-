"""Logistics Celery tasks."""
import logging
from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def process_courier_webhook(self, log_id: int):
    """Retry processing a courier webhook log entry."""
    try:
        from .models import CourierWebhookLog, Shipment
        log = CourierWebhookLog.objects.get(id=log_id, processed=False)
        tracking_number = log.tracking_number
        courier = log.courier
        payload = log.raw_payload
        new_status = payload.get('status', '')

        status_map = {
            'picked_up': Shipment.STATUS_PICKED_UP,
            'in_transit': Shipment.STATUS_IN_TRANSIT,
            'out_for_delivery': Shipment.STATUS_OUT_FOR_DELIVERY,
            'delivered': Shipment.STATUS_DELIVERED,
            'failed': Shipment.STATUS_FAILED,
            'returned': Shipment.STATUS_RETURNED,
        }

        try:
            shipment = Shipment.objects.get(
                tracking_number=tracking_number, courier=courier
            )
            internal_status = status_map.get(new_status.lower(), shipment.status)
            shipment.status = internal_status
            if internal_status == Shipment.STATUS_DELIVERED:
                from django.utils import timezone
                shipment.actual_delivery = timezone.now()
            shipment.save(update_fields=['status', 'actual_delivery', 'updated_at'])
            log.processed = True
            log.save(update_fields=['processed'])
            logger.info(f'Processed webhook log {log_id}: {tracking_number} -> {internal_status}')
        except Shipment.DoesNotExist:
            log.error_message = f'Shipment not found: {tracking_number}'
            log.save(update_fields=['error_message'])

    except Exception as exc:
        logger.error(f'process_courier_webhook failed for log {log_id}: {exc}')
        raise self.retry(exc=exc)
