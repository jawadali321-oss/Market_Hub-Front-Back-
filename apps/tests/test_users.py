"""
Unit Tests — users app
Models: CustomUser, SellerProfile, EmailVerificationToken,
        PasswordResetToken, UserAddress, UserDevice
"""
import uuid
from django.test import TestCase
from django.utils import timezone


def make_user(**kwargs):
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    defaults = dict(
        email=f'user_{uid}@test.com',
        password='StrongPass123!',
        role='buyer',
        is_active=True,
    )
    defaults.update(kwargs)
    return CustomUser.objects.create_user(**defaults)


class TestCustomUser(TestCase):

    def test_buyer_defaults(self):
        user = make_user(role='buyer')
        self.assertEqual(user.role, 'buyer')
        self.assertFalse(user.is_verified)
        self.assertFalse(user.is_2fa_enabled)
        self.assertEqual(user.kyc_status, 'not_submitted')
        self.assertEqual(user.stripe_account_id, '')
        self.assertEqual(user.language, 'en')

    def test_seller_defaults(self):
        user = make_user(role='seller', kyc_status='approved')
        self.assertEqual(user.role, 'seller')
        self.assertEqual(user.kyc_status, 'approved')

    def test_email_unique(self):
        make_user(email='dup@test.com')
        with self.assertRaises(Exception):
            make_user(email='dup@test.com')

    def test_str(self):
        user = make_user(role='buyer')
        self.assertIn('buyer', str(user))

    def test_is_buyer_property(self):
        user = make_user(role='buyer')
        self.assertTrue(user.is_buyer)
        self.assertFalse(user.is_seller)

    def test_is_seller_property(self):
        user = make_user(role='seller')
        self.assertTrue(user.is_seller)
        self.assertFalse(user.is_buyer)

    def test_stripe_account_id_save(self):
        user = make_user(role='seller')
        uid = uuid.uuid4().hex[:8]
        user.stripe_account_id = f'acct_{uid}'
        user.save(update_fields=['stripe_account_id'])
        user.refresh_from_db()
        self.assertEqual(user.stripe_account_id, f'acct_{uid}')

    def test_request_pii_wipe(self):
        user = make_user()
        self.assertIsNone(user.pii_wipe_requested_at)
        user.request_pii_wipe()
        user.refresh_from_db()
        self.assertIsNotNone(user.pii_wipe_requested_at)

    def test_kyc_status_choices(self):
        user = make_user(role='seller')
        for status in ['not_submitted', 'pending', 'approved', 'rejected']:
            user.kyc_status = status
            user.save(update_fields=['kyc_status'])
            user.refresh_from_db()
            self.assertEqual(user.kyc_status, status)


class TestSellerProfile(TestCase):

    def test_create_seller_profile(self):
        from apps.users.models import SellerProfile
        user = make_user(role='seller')
        profile, _ = SellerProfile.objects.get_or_create(user=user, defaults={'store_name': 'Test Store'})
        self.assertIsNotNone(profile.store_name)
        self.assertEqual(profile.rating_avg, 0)
        self.assertEqual(profile.total_sales, 0)

    def test_str(self):
        from apps.users.models import SellerProfile
        user = make_user(role='seller')
        profile, _ = SellerProfile.objects.get_or_create(user=user, defaults={'store_name': 'My Shop'})
        self.assertIn(user.email, str(profile))

    def test_one_to_one_enforcement(self):
        from apps.users.models import SellerProfile
        user = make_user(role='seller')
        SellerProfile.objects.get_or_create(user=user, defaults={'store_name': 'Shop1'})
        with self.assertRaises(Exception):
            SellerProfile.objects.create(user=user, store_name='Shop2')


class TestEmailVerificationToken(TestCase):

    def test_token_created(self):
        from apps.users.models import EmailVerificationToken
        user = make_user()
        token = EmailVerificationToken.objects.create(user=user)
        self.assertFalse(token.is_used)
        self.assertIsNotNone(token.token)

    def test_token_not_expired_by_default(self):
        from apps.users.models import EmailVerificationToken
        user = make_user()
        token = EmailVerificationToken.objects.create(user=user)
        self.assertFalse(token.is_expired)

    def test_token_unique(self):
        from apps.users.models import EmailVerificationToken
        from django.db import IntegrityError
        user = make_user()
        t = EmailVerificationToken.objects.create(user=user)
        with self.assertRaises(Exception):
            EmailVerificationToken.objects.create(user=user, token=t.token)


class TestPasswordResetToken(TestCase):

    def test_token_created(self):
        from apps.users.models import PasswordResetToken
        user = make_user()
        token = PasswordResetToken.objects.create(user=user)
        self.assertFalse(token.is_used)
        self.assertFalse(token.is_expired)

    def test_token_expired(self):
        from apps.users.models import PasswordResetToken
        user = make_user()
        token = PasswordResetToken.objects.create(user=user)
        token.created_at = timezone.now() - timezone.timedelta(hours=2)
        token.save()
        self.assertTrue(token.is_expired)


class TestUserAddress(TestCase):

    def test_create_address(self):
        from apps.users.models import UserAddress
        user = make_user()
        addr = UserAddress.objects.create(
            user=user, label='Home',
            street='123 Main St', city='Lahore',
            state='Punjab', postal_code='54000',
        )
        self.assertEqual(addr.city, 'Lahore')
        self.assertEqual(addr.country, 'Pakistan')

    def test_only_one_default_address(self):
        from apps.users.models import UserAddress
        user = make_user()
        a1 = UserAddress.objects.create(
            user=user, label='Home', street='1 St',
            city='Lahore', state='Punjab', postal_code='54000',
            is_default=True,
        )
        a2 = UserAddress.objects.create(
            user=user, label='Work', street='2 St',
            city='Lahore', state='Punjab', postal_code='54000',
            is_default=True,
        )
        a1.refresh_from_db()
        self.assertFalse(a1.is_default)
        self.assertTrue(a2.is_default)


class TestUserDevice(TestCase):

    def test_create_device(self):
        from apps.users.models import UserDevice
        user = make_user()
        device = UserDevice.objects.create(
            user=user,
            fcm_token=f'tok_{uuid.uuid4().hex}',
            platform='android',
        )
        self.assertTrue(device.is_active)
        self.assertEqual(device.platform, 'android')

    def test_fcm_token_unique(self):
        from apps.users.models import UserDevice
        user = make_user()
        token = f'tok_{uuid.uuid4().hex}'
        UserDevice.objects.create(user=user, fcm_token=token, platform='android')
        with self.assertRaises(Exception):
            UserDevice.objects.create(user=user, fcm_token=token, platform='ios')
