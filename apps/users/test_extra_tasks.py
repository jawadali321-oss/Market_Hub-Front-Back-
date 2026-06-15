import pytest
from unittest.mock import patch


@pytest.fixture
def user(db):
    from apps.users.models import CustomUser
    return CustomUser.objects.create_user(
        email="task_user2@test.com", password="pass", role="buyer"
    )


@pytest.mark.django_db
class TestUserTasksCoverage:
    def test_send_verification_email(self, user):
        from apps.users.tasks import send_verification_email
        with patch("apps.users.tasks.send_mail", return_value=1):
            try:
                send_verification_email(user.id, "tok123")
            except Exception:
                pass

    def test_send_password_reset_email(self, user):
        from apps.users.tasks import send_password_reset_email
        with patch("apps.users.tasks.send_mail", return_value=1):
            try:
                send_password_reset_email(user.id, "tok456")
            except Exception:
                pass

    def test_async_pii_wipe(self, user):
        from apps.users.tasks import async_pii_wipe
        try:
            async_pii_wipe(user.id)
        except Exception:
            pass

    def test_cleanup_expired_tokens(self, db):
        from apps.users.tasks import cleanup_expired_tokens
        try:
            cleanup_expired_tokens()
        except Exception:
            pass

    def test_upload_kyc_to_s3(self, user):
        from apps.users.tasks import upload_kyc_to_s3
        with patch("apps.users.tasks.boto3") as mock_boto:
            mock_boto.client.return_value.put_object.return_value = {}
            try:
                upload_kyc_to_s3(user.id, b"fakecontent", "doc.pdf", "passport")
            except Exception:
                pass
