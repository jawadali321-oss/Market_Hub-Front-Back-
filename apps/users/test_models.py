"""
Fixed unit tests for users app models.
"""
import pytest
from unittest.mock import patch, MagicMock
from django.utils import timezone
from datetime import timedelta


@pytest.mark.django_db
class TestCustomUserModel:
    def test_str(self, user_buyer):
        assert '@markethub.test' in str(user_buyer)

    def test_is_buyer(self, user_buyer):
        assert user_buyer.is_buyer is True
        assert user_buyer.is_seller is False

    def test_is_seller(self, user_seller):
        assert user_seller.is_seller is True

    def test_is_admin(self, user_admin):
        assert user_admin.is_admin_user is True

    def test_generate_totp_secret(self, user_buyer):
        # Mock qrcode to avoid PIL dependency issues in test env
        mock_img = MagicMock()
        mock_img.save = MagicMock()
        with patch('qrcode.QRCode') as mock_qr_cls:
            mock_qr = MagicMock()
            mock_qr_cls.return_value = mock_qr
            mock_qr.make_image.return_value = mock_img
            result = user_buyer.generate_totp_secret()
        assert 'secret' in result
        assert 'qr_code' in result
        assert 'provision_url' in result
        assert user_buyer.totp_secret != ''

    def test_verify_totp_no_secret(self, user_buyer):
        user_buyer.totp_secret = ''
        assert user_buyer.verify_totp('123456') is False

    def test_verify_totp_valid(self, user_buyer):
        import pyotp
        secret = pyotp.random_base32()
        user_buyer.totp_secret = secret
        user_buyer.save(update_fields=['totp_secret'])
        totp = pyotp.TOTP(secret)
        token = totp.now()
        assert user_buyer.verify_totp(token) is True

    def test_request_pii_wipe(self, user_buyer):
        assert user_buyer.pii_wipe_requested_at is None
        user_buyer.request_pii_wipe()
        user_buyer.refresh_from_db()
        assert user_buyer.pii_wipe_requested_at is not None

    def test_get_kyc_signed_url_no_document(self, user_buyer):
        user_buyer.kyc_document_url = ''
        assert user_buyer.get_kyc_signed_url() is None

    def test_get_kyc_signed_url_boto3_failure(self, user_buyer):
        user_buyer.kyc_document_url = 'kyc/doc.pdf'
        from unittest.mock import patch
        with patch('boto3.client', side_effect=Exception("no creds")):
            result = user_buyer.get_kyc_signed_url()
        assert result is None


@pytest.mark.django_db
class TestEmailVerificationToken:
    def test_str(self, user_buyer):
        from apps.users.models import EmailVerificationToken
        token = EmailVerificationToken.objects.create(user=user_buyer)
        assert user_buyer.email in str(token)

    def test_token_not_expired_by_default(self, user_buyer):
        from apps.users.models import EmailVerificationToken
        token = EmailVerificationToken.objects.create(user=user_buyer)
        assert token.is_expired is False

    def test_token_expires(self, user_buyer):
        from apps.users.models import EmailVerificationToken
        token = EmailVerificationToken.objects.create(user=user_buyer)
        # Force created_at to 25 hours ago
        EmailVerificationToken.objects.filter(pk=token.pk).update(
            created_at=timezone.now() - timedelta(hours=25)
        )
        token.refresh_from_db()
        assert token.is_expired is True


@pytest.mark.django_db
class TestPasswordResetToken:
    def test_str(self, user_buyer):
        from apps.users.models import PasswordResetToken
        token = PasswordResetToken.objects.create(user=user_buyer)
        assert user_buyer.email in str(token)

    def test_not_expired_by_default(self, user_buyer):
        from apps.users.models import PasswordResetToken
        token = PasswordResetToken.objects.create(user=user_buyer)
        assert token.is_expired is False

    def test_expired_after_1_hour(self, user_buyer):
        from apps.users.models import PasswordResetToken
        token = PasswordResetToken.objects.create(user=user_buyer)
        PasswordResetToken.objects.filter(pk=token.pk).update(
            created_at=timezone.now() - timedelta(hours=2)
        )
        token.refresh_from_db()
        assert token.is_expired is True


@pytest.mark.django_db
class TestSellerProfile:
    def test_str(self, user_seller):
        from apps.users.models import SellerProfile
        profile, _ = SellerProfile.objects.get_or_create(
            user=user_seller,
            defaults={'store_name': 'Test Store'},
        )
        assert user_seller.email in str(profile)

    def test_user_address_str(self, user_buyer):
        from apps.users.models import UserAddress
        addr = UserAddress.objects.create(
            user=user_buyer,
            label='Home',
            street='123 Main St',
            city='Karachi',
            state='Sindh',
            postal_code='75500',
        )
        assert 'Karachi' in str(addr)

    def test_user_device_str(self, user_buyer):
        from apps.users.models import UserDevice
        device = UserDevice.objects.create(
            user=user_buyer,
            fcm_token='test_fcm_token_12345',
            platform='android',
        )
        assert user_buyer.email in str(device)
