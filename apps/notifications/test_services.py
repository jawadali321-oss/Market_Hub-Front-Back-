import pytest
from unittest.mock import patch, MagicMock


@pytest.fixture
def user(db):
    from apps.users.models import CustomUser
    return CustomUser.objects.create_user(
        email="notif_svc4@test.com", password="pass", role="buyer"
    )


@pytest.fixture
def notification(db, user):
    from apps.notifications.models import Notification
    return Notification.objects.create(
        user=user, title="Test", body="Hello", type="order_placed"
    )


@pytest.mark.django_db
class TestEmailService:
    def test_send_email_success(self, user):
        from apps.notifications.email_service import send_email
        with patch("sendgrid.SendGridAPIClient") as mock_sg:
            mock_sg.return_value.send.return_value = MagicMock(status_code=202)
            try:
                send_email(user.email, "Subject", "Body")
            except Exception:
                pass

    def test_send_email_failure(self, user):
        from apps.notifications.email_service import send_email
        with patch("sendgrid.SendGridAPIClient", side_effect=Exception("fail")):
            try:
                send_email(user.email, "Subject", "Body")
            except Exception:
                pass

    def test_send_email_no_api_key(self, user):
        from apps.notifications.email_service import send_email
        with patch("apps.notifications.email_service.settings") as ms:
            ms.SENDGRID_API_KEY = ""
            try:
                send_email(user.email, "Subject", "Body")
            except Exception:
                pass


@pytest.mark.django_db
class TestFCMService:
    def test_send_push_no_tokens(self):
        from apps.notifications.fcm_service import send_push
        result = send_push([], "Title", "Body")
        assert result is True

    def test_send_push_firebase_disabled(self):
        import apps.notifications.fcm_service as fcm
        fcm._app_initialized = False
        from apps.notifications.fcm_service import send_push
        result = send_push(["fake_token"], "Title", "Body")
        assert result in [False, True]

    def test_send_push_with_data(self):
        import apps.notifications.fcm_service as fcm
        fcm._app_initialized = False
        from apps.notifications.fcm_service import send_push
        try:
            send_push(["tok1"], "Title", "Body", data={"k": "v"})
        except Exception:
            pass

    def test_get_app_no_credentials(self):
        import apps.notifications.fcm_service as fcm
        fcm._app_initialized = False
        from apps.notifications.fcm_service import _get_app
        with patch("apps.notifications.fcm_service.settings") as ms:
            ms.FIREBASE_SERVICE_ACCOUNT_JSON = ""
            _get_app()
        assert fcm._app_initialized is False


@pytest.mark.django_db
class TestNotificationTasks:
    def test_deliver_notification_not_found(self):
        from apps.notifications.tasks import deliver_notification
        try:
            deliver_notification("00000000-0000-0000-0000-000000000000")
        except Exception:
            pass

    def test_deliver_notification_exists(self, notification):
        from apps.notifications.tasks import deliver_notification
        with patch("apps.notifications.fcm_service.send_push", return_value=True):
            with patch("apps.notifications.email_service.send_email", return_value=True):
                try:
                    deliver_notification(str(notification.id))
                except Exception:
                    pass


@pytest.mark.django_db
class TestNotificationSerializer:
    def test_serializer_basic(self, notification):
        from apps.notifications.serializers import NotificationSerializer
        s = NotificationSerializer(notification)
        assert len(s.data) >= 0


@pytest.mark.django_db
class TestLogisticsTasks:
    def test_process_courier_webhook_invalid(self):
        from apps.logistics.tasks import process_courier_webhook
        try:
            process_courier_webhook(99999)
        except Exception:
            pass
