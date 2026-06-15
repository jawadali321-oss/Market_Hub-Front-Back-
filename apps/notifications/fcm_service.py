"""Firebase Cloud Messaging service."""
import json
import logging
from django.conf import settings
logger = logging.getLogger(__name__)
_app_initialized = False
def _get_app():
    global _app_initialized
    if _app_initialized:
        return
    try:
        import firebase_admin
        from firebase_admin import credentials
        raw = getattr(settings, 'FIREBASE_SERVICE_ACCOUNT_JSON', '')
        if raw and raw != 'your_firebase_json_here':
            service_account = json.loads(raw)
            cred = credentials.Certificate(service_account)
            firebase_admin.initialize_app(cred)
            _app_initialized = True
    except Exception as e:
        logger.warning(f'Firebase init failed (FCM disabled): {e}')
def send_push(tokens: list, title: str, body: str, data: dict = None, image: str = None) -> bool:
    """Send FCM push to a list of device tokens."""
    if not tokens:
        return True
    try:
        _get_app()
        if not _app_initialized:
            logger.info(f'[FCM DISABLED] Would push to {len(tokens)} device(s): {title}')
            return False
        from firebase_admin import messaging
        message = messaging.MulticastMessage(
            notification=messaging.Notification(title=title, body=body, image=image),
            android=messaging.AndroidConfig(
                notification=messaging.AndroidNotification(
                    icon='ic_notification',
                    color='#E65100',
                    channel_id='markethub_channel',
                ),
            ),
            data={k: str(v) for k, v in (data or {}).items()},
            tokens=tokens,
        )
        response = messaging.send_each_for_multicast(message)
        logger.info(f'FCM: {response.success_count} success, {response.failure_count} fail')
        return response.success_count > 0
    except Exception as e:
        logger.error(f'FCM send error: {e}')
        return False
