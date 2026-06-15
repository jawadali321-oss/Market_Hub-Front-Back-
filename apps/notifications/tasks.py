"""Celery tasks for notification delivery."""
import logging
from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def deliver_notification(self, notification_id: str, email_template: str = None):
    """Deliver push + email for a Notification record."""
    try:
        from .models import Notification
        from .fcm_service import send_push
        from .email_service import send_email
        from apps.users.models import UserDevice

        notification = Notification.objects.select_related('user').get(id=notification_id)
        user = notification.user

        # Push to all user's registered FCM tokens
        tokens = list(
            UserDevice.objects.filter(user=user, is_active=True)
            .values_list('fcm_token', flat=True)
        )
        if tokens:
            send_push(
                tokens=tokens,
                title=notification.title,
                body=notification.body,
                data={'deep_link': notification.deep_link, 'type': notification.type, 'image_url': notification.image_url or ''},
                image=notification.image_url or None,
            )

        # Email notification
        if email_template:
            send_email(
                to_email=user.email,
                subject=notification.title,
                body=notification.body,
                template_key=email_template,
                template_data=notification.metadata,
            )
    except Exception as exc:
        logger.error(f'deliver_notification failed for {notification_id}: {exc}')
        raise self.retry(exc=exc)
