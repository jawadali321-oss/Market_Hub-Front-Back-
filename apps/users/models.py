"""
MarketHub User Models.
CustomUser: email-based auth, role(buyer|seller|admin), 2FA, KYC.
SellerProfile: extended profile for sellers.
EmailVerificationToken: email verification.
PasswordResetToken: password reset flow.
"""
import uuid
import base64
import io
from datetime import timedelta
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.conf import settings
import pyotp
import qrcode
from .managers import CustomUserManager


class CustomUser(AbstractBaseUser, PermissionsMixin):
    """
    Custom user model: email-based, supports buyer/seller/admin roles,
    optional 2FA via TOTP, KYC verification for sellers.
    """

    ROLE_BUYER = 'buyer'
    ROLE_SELLER = 'seller'
    ROLE_ADMIN = 'admin'
    ROLE_CHOICES = [
        (ROLE_BUYER, 'Buyer'),
        (ROLE_SELLER, 'Seller'),
        (ROLE_ADMIN, 'Admin'),
    ]

    KYC_PENDING = 'pending'
    KYC_APPROVED = 'approved'
    KYC_REJECTED = 'rejected'
    KYC_NOT_SUBMITTED = 'not_submitted'
    KYC_STATUS_CHOICES = [
        (KYC_NOT_SUBMITTED, 'Not Submitted'),
        (KYC_PENDING, 'Pending'),
        (KYC_APPROVED, 'Approved'),
        (KYC_REJECTED, 'Rejected'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(_('email address'), unique=True, db_index=True)
    display_name = models.CharField(max_length=150, blank=True)
    avatar_url = models.URLField(blank=True)
    AUTH_PROVIDER_EMAIL = 'email'
    AUTH_PROVIDER_GOOGLE = 'google'
    AUTH_PROVIDER_CHOICES = [
        ('email', 'Email'),
        ('google', 'Google'),
    ]
    auth_provider = models.CharField(max_length=20, choices=AUTH_PROVIDER_CHOICES, default='email')
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=ROLE_BUYER, db_index=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False, db_index=True)

    # 2FA
    totp_secret = models.CharField(max_length=64, blank=True)
    is_2fa_enabled = models.BooleanField(default=False)

    # KYC (sellers only)
    kyc_status = models.CharField(
        max_length=20, choices=KYC_STATUS_CHOICES, default=KYC_NOT_SUBMITTED
    )
    kyc_document_url = models.CharField(max_length=500, blank=True)  # S3 private key
    kyc_document_hash = models.CharField(max_length=64, blank=True)  # SHA256 for duplicate detection
    kyc_submitted_at = models.DateTimeField(null=True, blank=True)
    kyc_reviewed_at = models.DateTimeField(null=True, blank=True)
    kyc_rejection_reason = models.TextField(blank=True)

    # Language preference
    language = models.CharField(max_length=10, default='en')

    # Accessibility
    FONT_SIZE_CHOICES = [('normal','Normal'),('large','Large'),('xlarge','Extra Large')]
    font_size = models.CharField(max_length=10, choices=FONT_SIZE_CHOICES, default='normal')
    high_contrast = models.BooleanField(default=False)
    screen_reader = models.BooleanField(default=False)
    reduce_motion = models.BooleanField(default=False)

    # Rate limiting (tracked in Redis, but stored here for audit)
    login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    # GDPR
    pii_wipe_requested_at = models.DateTimeField(null=True, blank=True)
    stripe_account_id = models.CharField(max_length=100, blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_active = models.DateTimeField(null=True, blank=True)
    last_login = models.DateTimeField(null=True, blank=True)

    objects = CustomUserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    class Meta:
        verbose_name = _('User')
        verbose_name_plural = _('Users')
        indexes = [
            models.Index(fields=['email', 'is_active']),
            models.Index(fields=['role', 'is_verified']),
        ]

    def __str__(self):
        return f'{self.email} ({self.role})'

    @property
    def is_buyer(self):
        return self.role == self.ROLE_BUYER

    @property
    def is_seller(self):
        return self.role == self.ROLE_SELLER

    @property
    def is_admin_user(self):
        return self.role == self.ROLE_ADMIN

    def generate_totp_secret(self):
        """Generate a new TOTP secret and return QR code as base64 PNG."""
        secret = pyotp.random_base32()
        self.totp_secret = secret
        self.save(update_fields=['totp_secret'])

        totp = pyotp.TOTP(secret)
        provision_url = totp.provisioning_uri(
            name=self.email,
            issuer_name='MarketHub'
        )

        # Generate QR code
        qr = qrcode.QRCode(version=1, box_size=10, border=5)
        qr.add_data(provision_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color='black', back_color='white')

        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        qr_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')

        return {
            'secret': secret,
            'qr_code': f'data:image/png;base64,{qr_base64}',
            'provision_url': provision_url,
        }

    def verify_totp(self, token):
        """Verify a TOTP token against the user's secret."""
        if not self.totp_secret:
            return False
        totp = pyotp.TOTP(self.totp_secret)
        return totp.verify(token, valid_window=1)

    def enable_2fa(self, token):
        """Enable 2FA after verifying the initial token."""
        if self.verify_totp(token):
            self.is_2fa_enabled = True
            self.save(update_fields=['is_2fa_enabled'])
            return True
        return False

    def get_kyc_signed_url(self, expiry=900):
        """Generate a 15-minute signed S3 URL for KYC document."""
        if not self.kyc_document_url:
            return None
        try:
            import boto3
            from django.conf import settings
            s3 = boto3.client(
                's3',
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_S3_REGION_NAME,
            )
            return s3.generate_presigned_url(
                'get_object',
                Params={'Bucket': settings.AWS_S3_KYC_BUCKET_NAME, 'Key': self.kyc_document_url},
                ExpiresIn=expiry,
            )
        except Exception:
            return None

    def request_pii_wipe(self):
        """Mark user for GDPR PII deletion (processed async in 30 days)."""
        self.pii_wipe_requested_at = timezone.now()
        self.save(update_fields=['pii_wipe_requested_at'])


class SellerProfile(models.Model):
    """Extended profile for sellers. 1:1 with CustomUser."""
    user = models.OneToOneField(
        CustomUser, on_delete=models.CASCADE, related_name='seller_profile'
    )
    store_name = models.CharField(max_length=200)
    store_description = models.TextField(blank=True)
    store_logo_url = models.URLField(blank=True)
    bank_account_encrypted = models.BinaryField(blank=True, null=True)
    stripe_account_id = models.CharField(max_length=100, blank=True, default="")
    paypal_email = models.EmailField(blank=True)
    rating_avg = models.DecimalField(max_digits=3, decimal_places=2, default=0.00)
    reputation_score = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    total_sales = models.PositiveIntegerField(default=0)
    total_revenue = models.DecimalField(max_digits=15, decimal_places=2, default=0.00)
    response_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    return_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    is_featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_active = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Seller Profile'
        verbose_name_plural = 'Seller Profiles'

    def __str__(self):
        return f'{self.store_name} ({self.user.email})'


class EmailVerificationToken(models.Model):
    """One-time email verification token (expires in 24h)."""
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='verification_tokens')
    token = models.UUIDField(default=uuid.uuid4, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_used = models.BooleanField(default=False)

    class Meta:
        verbose_name = 'Email Verification Token'

    @property
    def is_expired(self):
        from django.conf import settings
        expiry_hours = getattr(settings, 'EMAIL_VERIFICATION_EXPIRY_HOURS', 24)
        return timezone.now() > self.created_at + timedelta(hours=expiry_hours)

    def __str__(self):
        return f'Verification token for {self.user.email}'


class PasswordResetToken(models.Model):
    """One-time password reset token (expires in 1h)."""
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='reset_tokens')
    token = models.UUIDField(default=uuid.uuid4, unique=True, db_index=True)
    otp = models.CharField(max_length=6, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    is_used = models.BooleanField(default=False)

    class Meta:
        verbose_name = 'Password Reset Token'

    @property
    def is_expired(self):
        return timezone.now() > self.created_at + timedelta(hours=1)

    def __str__(self):
        return f'Reset token for {self.user.email}'


class UserAddress(models.Model):
    """User address book - multiple saved addresses."""
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='addresses')
    label = models.CharField(max_length=50, default='Home')  # Home, Work, etc.
    street = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    country = models.CharField(max_length=100, default='Pakistan')
    full_name = models.CharField(max_length=100, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    postal_code = models.CharField(max_length=20)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'User Address'
        verbose_name_plural = 'User Addresses'
        ordering = ['-is_default', '-created_at']

    def save(self, *args, **kwargs):
        # Ensure only one default address per user
        if self.is_default:
            UserAddress.objects.filter(user=self.user, is_default=True).exclude(pk=self.pk).update(is_default=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.label} - {self.city}, {self.country}'


class UserDevice(models.Model):
    """FCM push notification token per user device."""
    PLATFORM_ANDROID = 'android'
    PLATFORM_IOS = 'ios'
    PLATFORM_WEB = 'web'
    PLATFORM_CHOICES = [
        (PLATFORM_ANDROID, 'Android'),
        (PLATFORM_IOS, 'iOS'),
        (PLATFORM_WEB, 'Web'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='devices',
    )
    fcm_token = models.CharField(max_length=500, unique=True)
    platform = models.CharField(
        max_length=10, choices=PLATFORM_CHOICES, default=PLATFORM_ANDROID
    )
    device_id = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_active = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'User Device'
        indexes = [models.Index(fields=['user', 'is_active'])]

    def __str__(self):
        return f'{self.user.email} [{self.platform}]'
