"""
Async Celery tasks for the users app.
Email verification, password reset, PII wipe, KYC upload.
"""
import logging
import boto3
from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_verification_email(self, user_id, token):
    """Send email verification link to new user."""
    try:
        from .models import CustomUser
        user = CustomUser.objects.get(id=user_id)
        verify_url = f"{settings.FRONTEND_URL}/verify-email/{token}"
        name = user.display_name or user.email

        subject = 'Verify your MarketHub account'
        text_content = f'Hello {name},\n\nClick to verify your account: {verify_url}\n\nThis link expires in 24 hours.\n\nIf you did not create an account, ignore this email.\n\n— MarketHub Team'
        html_content = f'''<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#FFF8F5;font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#FFF8F5;padding:48px 0;">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:20px;overflow:hidden;box-shadow:0 8px 32px rgba(150,73,0,0.12);">
        <tr>
          <td style="background:linear-gradient(135deg,#F57C00 0%,#964900 100%);padding:36px 48px;text-align:center;">
            <span style="color:#ffffff;font-size:24px;font-weight:800;letter-spacing:-0.5px;">MarketHub</span>
            <p style="color:rgba(255,255,255,0.85);margin:8px 0 0;font-size:12px;letter-spacing:1px;text-transform:uppercase;">Account Verification</p>
          </td>
        </tr>
        <tr>
          <td style="padding:48px 48px 32px;">
            <h2 style="color:#241912;margin:0 0 12px;font-size:22px;font-weight:700;text-align:center;">Verify your email address</h2>
            <p style="color:#5E5E5E;font-size:15px;line-height:1.7;margin:0 0 32px;text-align:center;">Hi <strong style="color:#964900;">{name}</strong>,<br><br>Thanks for joining MarketHub! Please verify your email address to activate your account.</p>
            <table cellpadding="0" cellspacing="0" width="100%">
              <tr><td align="center" style="padding-bottom:32px;">
                <a href="{verify_url}" style="background:linear-gradient(135deg,#F57C00,#964900);color:#ffffff;padding:16px 48px;border-radius:12px;text-decoration:none;font-size:16px;font-weight:700;display:inline-block;">Verify My Account</a>
              </td></tr>
            </table>

            <p style="color:#B0B0B0;font-size:12px;margin:24px 0 0;text-align:center;">This link expires in <strong>24 hours</strong>. If you did not create a MarketHub account, you can safely ignore this email.</p>
          </td>
        </tr>
        <tr>
          <td style="background:#FFF1E6;padding:24px 48px;text-align:center;border-top:1px solid #FFD9B8;">
            <p style="color:#964900;font-size:13px;font-weight:600;margin:0 0 4px;">MarketHub</p>
            <p style="color:#B0B0B0;font-size:11px;margin:0;">© 2026 MarketHub. All rights reserved.</p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>'''

        msg = EmailMultiAlternatives(subject, text_content, settings.SENDGRID_FROM_EMAIL, [user.email])
        msg.attach_alternative(html_content, "text/html")
        msg.send()
        logger.info(f'Verification email sent to user {user_id}')
    except Exception as exc:
        logger.error(f'Failed to send verification email to user {user_id}: {exc}')
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_password_reset_email(self, user_id, token, otp="000000"):
    """Send password reset email."""
    try:
        from .models import CustomUser
        user = CustomUser.objects.get(id=user_id)
        otp_code = otp
        name = user.display_name or user.email

        subject = 'Reset your MarketHub password'
        text_content = 'Hello ' + name + ',\n\nYour MarketHub password reset OTP: ' + otp_code + '\n\nEnter this 6-digit code in the app.\n\nExpires in 1 hour. If you did not request this, ignore this email.\n\n— MarketHub Team'
        html_content = f'''<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#FFF8F5;font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#FFF8F5;padding:40px 0;">
    <tr><td align="center">
      <table width="560" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:24px;overflow:hidden;box-shadow:0 8px 40px rgba(230,81,0,0.12);">
        <tr>
          <td style="background:linear-gradient(135deg,#BF360C,#E65100);padding:36px 40px;text-align:center;">
            <h1 style="color:#ffffff;margin:0;font-size:28px;font-weight:900;letter-spacing:2px;">MarketHub</h1>
            <p style="color:rgba(255,255,255,0.75);margin:6px 0 0;font-size:13px;">Your trusted marketplace</p>
          </td>
        </tr>
        <tr>
          <td style="padding:40px 40px 24px;">
            <p style="color:#E65100;font-size:13px;font-weight:700;margin:0 0 8px;text-transform:uppercase;letter-spacing:1px;">Password Reset</p>
            <h2 style="color:#1A0800;margin:0 0 16px;font-size:24px;font-weight:800;">Hi {name},</h2>
            <p style="color:#5A4030;font-size:15px;line-height:1.7;margin:0 0 32px;">We received a request to reset your MarketHub password. Use the OTP code below in the app to set a new password.</p>
            <table cellpadding="0" cellspacing="0" width="100%">
              <tr><td align="center" style="padding:0 0 32px;">
                <p style="font-size:13px;color:#8A7060;margin:0 0 12px;font-weight:600;text-transform:uppercase;letter-spacing:1px;">Your One-Time Password</p>
                <div style="background:linear-gradient(135deg,#FFF3E0,#FFE0B2);border:2px solid #E65100;border-radius:16px;padding:24px 32px;display:inline-block;">
                  <p style="font-size:42px;font-weight:900;color:#E65100;letter-spacing:12px;margin:0;font-family:monospace;">{otp_code}</p>
                </div>
                <p style="color:#8A7060;font-size:12px;margin:12px 0 0;">⏱ Expires in <strong>1 hour</strong></p>
              </td></tr>
            </table>
            <table cellpadding="0" cellspacing="0" width="100%" style="background:#FFF8F5;border-radius:12px;margin-bottom:24px;">
              <tr><td style="padding:16px 20px;">
                <p style="margin:0;color:#5A4030;font-size:13px;line-height:1.6;">
                  1. Open the <strong>MarketHub</strong> app<br>
                  2. Go to <strong>Forgot Password</strong><br>
                  3. Enter your email and tap <strong>Send OTP</strong><br>
                  4. Enter the code above and set your new password
                </p>
              </td></tr>
            </table>
            <p style="color:#B0A090;font-size:12px;margin:0;line-height:1.6;">If you did not request a password reset, you can safely ignore this email. Your password will remain unchanged.</p>
          </td>
        </tr>
        <tr>
          <td style="background:#FFF3E0;padding:20px 40px;text-align:center;border-top:1px solid #FFE0B2;">
            <p style="color:#B0A090;font-size:12px;margin:0;">© 2026 MarketHub. All rights reserved.</p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>'''

        msg = EmailMultiAlternatives(subject, text_content, settings.SENDGRID_FROM_EMAIL, [user.email])
        msg.attach_alternative(html_content, "text/html")
        msg.send()
        logger.info(f'Password reset email sent to user {user_id}')
    except Exception as exc:
        logger.error(f'Failed to send reset email to user {user_id}: {exc}')
        raise self.retry(exc=exc)


@shared_task(bind=True)
def async_pii_wipe(self, user_id):
    """
    GDPR Art. 17 - Anonymise all PII for a user.
    Runs 30 days after account deletion request.
    """
    try:
        from .models import CustomUser
        user = CustomUser.objects.get(id=user_id)

        user.email = f'deleted_{user.id}@markethub.deleted'
        user.display_name = 'Deleted User'
        user.avatar_url = ''
        user.totp_secret = ''
        user.kyc_document_url = ''
        user.is_active = False
        user.is_verified = False
        user.save()

        from .models import UserAddress
        UserAddress.objects.filter(user=user).delete()

        logger.info(f'PII wipe completed for user {user_id}')
    except Exception as exc:
        logger.error(f'PII wipe failed for user {user_id}: {exc}')


@shared_task(bind=True, max_retries=3)
def upload_kyc_to_s3(self, user_id, file_content, filename, doc_type):
    """Upload KYC document to private S3 bucket."""
    try:
        from .models import CustomUser
        user = CustomUser.objects.get(id=user_id)

        s3 = boto3.client(
            's3',
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_S3_REGION_NAME,
        )

        import hashlib
        doc_hash = hashlib.sha256(file_content).hexdigest()

        # Duplicate KYC detection
        from .models import CustomUser as CU
        if CU.objects.filter(kyc_document_hash=doc_hash).exclude(id=user_id).exists():
            logger.warning(f'Duplicate KYC document detected for user {user_id}')
            user.kyc_status = 'rejected'
            user.kyc_rejection_reason = 'Duplicate document detected.'
            user.save(update_fields=['kyc_status', 'kyc_rejection_reason'])
            return

        s3_key = f'kyc/{user_id}/{doc_type}/{filename}'
        s3.put_object(
            Bucket=settings.AWS_S3_KYC_BUCKET_NAME,
            Key=s3_key,
            Body=file_content,
            ServerSideEncryption='AES256',
        )

        user.kyc_document_url = s3_key
        user.kyc_document_hash = doc_hash
        user.save(update_fields=['kyc_document_url', 'kyc_document_hash'])
        logger.info(f'KYC document uploaded for user {user_id}')
    except Exception as exc:
        logger.error(f'KYC upload failed for user {user_id}: {exc}')
        raise self.retry(exc=exc)


@shared_task
def cleanup_expired_tokens():
    """FIX 24: Delete expired OutstandingTokens to prevent unbounded table growth."""
    from django.utils import timezone
    from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
    deleted, _ = OutstandingToken.objects.filter(expires_at__lt=timezone.now()).delete()
    logger.info(f'Cleaned up {deleted} expired JWT tokens')
    return deleted


@shared_task(name='apps.users.tasks.clear_expired_sessions')
def clear_expired_sessions():
    """
    GAP-06 fix: Daily cleanup of expired Django sessions.
    """
    from django.contrib.sessions.backends.db import SessionStore
    from django.utils import timezone
    from django.contrib.sessions.models import Session
    expired = Session.objects.filter(expire_date__lt=timezone.now())
    count = expired.count()
    expired.delete()
    logger.info(f'Cleared {count} expired sessions')
    return count
