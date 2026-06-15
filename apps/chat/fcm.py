import json
import os
import logging
logger = logging.getLogger(__name__)

def send_fcm_push(user, title, body, data=None):
    try:
        import firebase_admin
        from firebase_admin import credentials, messaging
        if not firebase_admin._apps:
            sa_json = os.environ.get('FIREBASE_SERVICE_ACCOUNT_JSON', '')
            if sa_json:
                sa_dict = json.loads(sa_json)
                cred = credentials.Certificate(sa_dict)
                firebase_admin.initialize_app(cred)
        from apps.notifications.models import UserDevice
        devices = UserDevice.objects.filter(user=user, is_active=True).values_list('fcm_token', flat=True)
        for token in devices:
            if not token:
                continue
            message = messaging.Message(
                notification=messaging.Notification(title=title, body=body),
                data=data or {},
                token=token,
            )
            try:
                messaging.send(message)
                logger.info(f'FCM sent to {user.email}')
            except Exception as e:
                logger.warning(f'FCM failed for token {token}: {e}')
    except Exception as e:
        logger.warning(f'FCM push error: {e}')
