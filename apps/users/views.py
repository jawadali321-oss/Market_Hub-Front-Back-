"""
MarketHub User Views — SQA-fixed version.
Fixes applied:
  - Password reset invalidates all active JWT sessions (FIX 5)
  - enforce_max_sessions uses single prefetch query, not N+1 (FIX 6)
  - PII (email) removed from log messages (FIX 12)
"""
import logging
import uuid
from django.core.cache import cache
from django.utils import timezone
from django.conf import settings
from rest_framework import status, generics
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken

from .models import CustomUser, EmailVerificationToken, PasswordResetToken, UserAddress, SellerProfile
from .serializers import (
    RegisterSerializer, LoginSerializer, UserProfileSerializer,
    UpdateProfileSerializer, ChangePasswordSerializer, Enable2FASerializer,
    Verify2FASerializer, KYCUploadSerializer, PasswordResetRequestSerializer,
    PasswordResetConfirmSerializer, UserAddressSerializer, SellerProfileSerializer,
)
from .tasks import send_verification_email, send_password_reset_email, async_pii_wipe, upload_kyc_to_s3
from config.exceptions import success_response

logger = logging.getLogger(__name__)
MAX_CONCURRENT_SESSIONS = 5


def get_rate_limit_key(request, action):
    ip = request.META.get('HTTP_X_FORWARDED_FOR', request.META.get('REMOTE_ADDR', ''))
    return f'rate_limit:{action}:{ip}'


def check_login_rate_limit(request):
    key = get_rate_limit_key(request, 'login')
    attempts = cache.get(key, 0)
    if attempts >= 10:
        return True, True
    if attempts >= 5:
        return False, True
    return False, False


def increment_login_attempts(request):
    key = get_rate_limit_key(request, 'login')
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=900)


def reset_login_attempts(request):
    key = get_rate_limit_key(request, 'login')
    cache.delete(key)


def enforce_max_sessions(user):
    """
    FR-AUTH-008: Enforce maximum 5 concurrent device sessions.
    FIX 6: Use a single prefetch + set lookup instead of N+1 BlacklistedToken queries.
    """
    tokens = list(
        OutstandingToken.objects
        .filter(user=user)
        .prefetch_related('blacklistedtoken')
        .order_by('created_at')
    )

    # Single set of blacklisted JTIs — avoids per-token DB query
    blacklisted_jtis = set(
        BlacklistedToken.objects
        .filter(token__in=tokens)
        .values_list('token__jti', flat=True)
    )

    active_tokens = [t for t in tokens if t.jti not in blacklisted_jtis]

    if len(active_tokens) >= MAX_CONCURRENT_SESSIONS:
        oldest = active_tokens[0]
        BlacklistedToken.objects.get_or_create(token=oldest)
        # FIX 12: log user_id not email
        logger.info(f'Session limit reached for user {user.id}: blacklisted oldest token {oldest.jti}')


def _invalidate_all_sessions(user):
    """Blacklist every active JWT session for a user (used on password change/reset)."""
    tokens = OutstandingToken.objects.filter(user=user)
    blacklisted_jtis = set(
        BlacklistedToken.objects.filter(token__in=tokens).values_list('token__jti', flat=True)
    )
    to_blacklist = [t for t in tokens if t.jti not in blacklisted_jtis]
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=t) for t in to_blacklist],
        ignore_conflicts=True,
    )
    logger.info(f'Invalidated {len(to_blacklist)} sessions for user {user.id}')


@extend_schema(request=RegisterSerializer, responses={201: None})
class RegisterView(APIView):
    """POST /api/v1/auth/register/"""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'success': False, 'data': None, 'error': ' | '.join(f'{k}: {v[0]}' for k,v in serializer.errors.items()), 'pagination': None},
                status=status.HTTP_400_BAD_REQUEST
            )
        user = serializer.save()
        token = EmailVerificationToken.objects.create(user=user)
        send_verification_email.delay(str(user.id), str(token.token))
        # FIX 12: do not log email in response/logs
        return Response(
            {'success': True, 'data': {'user_id': str(user.id)}, 'error': None, 'pagination': None},
            status=status.HTTP_201_CREATED,
        )


@extend_schema(request=LoginSerializer, responses={200: UserProfileSerializer})
class LoginView(APIView):
    """POST /api/v1/auth/login/"""
    permission_classes = [AllowAny]

    def post(self, request):
        is_blocked, requires_captcha = check_login_rate_limit(request)
        if is_blocked:
            return Response(
                {'success': False, 'data': None,
                 'error': 'Too many failed attempts. Account temporarily blocked.',
                 'pagination': None},
                status=status.HTTP_429_TOO_MANY_REQUESTS
            )

        serializer = LoginSerializer(data=request.data, context={'request': request})
        if not serializer.is_valid():
            increment_login_attempts(request)
            return Response(
                {'success': False,
                 'data': {'requires_captcha': requires_captcha},
                 'error': ' | '.join(f'{k}: {v[0]}' for k,v in serializer.errors.items()), 'pagination': None},
                status=status.HTTP_401_UNAUTHORIZED
            )

        user = serializer.validated_data['user']
        reset_login_attempts(request)
        enforce_max_sessions(user)

        refresh = RefreshToken.for_user(user)
        access_token = str(refresh.access_token)
        refresh_token = str(refresh)

        user.last_login = timezone.now()
        user.save(update_fields=['last_login'])

        response = success_response(
            data={'access_token': access_token, 'refresh_token': refresh_token, 'user': UserProfileSerializer(user).data},
            message='Login successful.',
        )
        response.set_cookie(
            key='refresh_token', value=refresh_token,
            httponly=True, secure=not settings.DEBUG,
            samesite='Strict', max_age=7 * 24 * 3600,
        )
        return response


@extend_schema(request=LoginSerializer, responses={200: None})
class LogoutView(APIView):
    """POST /api/v1/auth/logout/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            refresh_token = request.COOKIES.get('refresh_token') or request.data.get('refresh')
            if refresh_token:
                token = RefreshToken(refresh_token)
                token.blacklist()
        except TokenError:
            pass
        # Blacklist access token JTI in cache
        try:
            from rest_framework_simplejwt.tokens import AccessToken
            from django.core.cache import cache
            auth_header = request.headers.get('Authorization', '')
            if auth_header.startswith('Bearer '):
                access_token = AccessToken(auth_header.split(' ')[1])
                jti = access_token['jti']
                exp = access_token['exp']
                import time
                ttl = max(int(exp - time.time()), 0)
                cache.set(f'blacklisted_jti_{jti}', True, timeout=ttl)
        except Exception:
            pass
        response = success_response(message='Logged out successfully.')
        response.delete_cookie('refresh_token')
        return response


@extend_schema(request=LoginSerializer, responses={200: None})
class TokenRefreshView(APIView):
    """POST /api/v1/auth/token/refresh/"""
    permission_classes = [AllowAny]

    def post(self, request):
        refresh_token = request.COOKIES.get('refresh_token') or request.data.get('refresh')
        if not refresh_token:
            return Response(
                {'success': False, 'data': None,
                 'error': 'Refresh token not provided.', 'pagination': None},
                status=status.HTTP_401_UNAUTHORIZED
            )
        try:
            token = RefreshToken(refresh_token)
            access_token = str(token.access_token)
            response = success_response(data={'access_token': access_token})
            new_refresh = str(token)
            response.set_cookie(
                key='refresh_token', value=new_refresh,
                httponly=True, secure=not settings.DEBUG,
                samesite='Strict', max_age=7 * 24 * 3600,
            )
            return response
        except TokenError as e:
            return Response(
                {'success': False, 'data': None, 'error': str(e), 'pagination': None},
                status=status.HTTP_401_UNAUTHORIZED
            )


@extend_schema(request=UpdateProfileSerializer, responses={200: UserProfileSerializer})
class ProfileView(APIView):
    """GET/PATCH /api/v1/auth/me/"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return success_response(data=UserProfileSerializer(request.user).data)

    def patch(self, request):
        serializer = UpdateProfileSerializer(request.user, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(
                {'success': False, 'data': None, 'error': ' | '.join(f'{k}: {v[0]}' for k,v in serializer.errors.items()), 'pagination': None},
                status=status.HTTP_400_BAD_REQUEST
            )
        serializer.save()
        return success_response(
            data=UserProfileSerializer(request.user).data,
            message='Profile updated successfully.',
        )


@extend_schema(request=None, responses={200: None})
class VerifyEmailView(APIView):
    """GET /api/v1/auth/verify-email/{token}/"""
    permission_classes = [AllowAny]

    def get(self, request, token):
        try:
            verification = EmailVerificationToken.objects.select_related('user').get(
                token=token, is_used=False
            )
        except EmailVerificationToken.DoesNotExist:
            from django.http import HttpResponse
            html_err = '''<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Invalid Link - MarketHub</title></head>
<body style="margin:0;padding:0;background:#FFF8F5;font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;min-height:100vh;display:flex;align-items:center;justify-content:center;">
  <div style="text-align:center;padding:48px 32px;max-width:420px;margin:auto;">
    <div style="width:80px;height:80px;background:#FFE0E0;border-radius:50%;margin:0 auto 24px;line-height:80px;font-size:36px;">✕</div>
    <h1 style="color:#241912;font-size:24px;font-weight:800;margin:0 0 12px;">Invalid Link</h1>
    <p style="color:#5E5E5E;font-size:15px;line-height:1.7;margin:0 0 24px;">This verification link is invalid or has already been used.</p>
    <p style="color:#B0B0B0;font-size:12px;margin:0;">© 2026 MarketHub. All rights reserved.</p>
  </div>
</body>
</html>'''
            return HttpResponse(html_err, content_type='text/html', status=400)
        if verification.is_expired:
            from django.http import HttpResponse
            html_exp = '''<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Link Expired - MarketHub</title></head>
<body style="margin:0;padding:0;background:#FFF8F5;font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;min-height:100vh;display:flex;align-items:center;justify-content:center;">
  <div style="text-align:center;padding:48px 32px;max-width:420px;margin:auto;">
    <div style="width:80px;height:80px;background:#FFF1E6;border-radius:50%;margin:0 auto 24px;line-height:80px;font-size:36px;">⏱</div>
    <h1 style="color:#241912;font-size:24px;font-weight:800;margin:0 0 12px;">Link Expired</h1>
    <p style="color:#5E5E5E;font-size:15px;line-height:1.7;margin:0 0 24px;">This verification link has expired. Please register again to get a new link.</p>
    <p style="color:#B0B0B0;font-size:12px;margin:0;">© 2026 MarketHub. All rights reserved.</p>
  </div>
</body>
</html>'''
            return HttpResponse(html_exp, content_type='text/html', status=400)
        verification.user.is_verified = True
        verification.user.save(update_fields=['is_verified'])
        verification.is_used = True
        verification.save(update_fields=['is_used'])
        from django.http import HttpResponse
        html = '''<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Email Verified - MarketHub</title>
</head>
<body style="margin:0;padding:0;background:#FFF8F5;font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;min-height:100vh;display:flex;align-items:center;justify-content:center;">
  <div style="text-align:center;padding:48px 32px;max-width:420px;margin:auto;">
    <div style="width:80px;height:80px;background:linear-gradient(135deg,#F57C00,#964900);border-radius:50%;margin:0 auto 24px;display:flex;align-items:center;justify-content:center;box-shadow:0 8px 24px rgba(245,124,0,0.35);">
      <span style="color:white;font-size:36px;line-height:80px;">✓</span>
    </div>
    <h1 style="color:#241912;font-size:26px;font-weight:800;margin:0 0 12px;letter-spacing:-0.5px;">Email Verified!</h1>
    <p style="color:#5E5E5E;font-size:15px;margin:0 0 32px;line-height:1.7;">You can now open the app and log in.</p>
    <p style="color:#B0B0B0;font-size:12px;margin:0;">© 2026 MarketHub. All rights reserved.</p>
  </div>
</body>
</html>'''
        return HttpResponse(html, content_type='text/html')


@extend_schema(request=Enable2FASerializer, responses={200: None})
class Enable2FAView(APIView):
    """POST /api/v1/auth/2fa/enable/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = request.user.generate_totp_secret()
        return success_response(data={
            'qr_code': data['qr_code'],
            'secret': data['secret'],
            'message': 'Scan QR with authenticator, then verify via POST /2fa/verify/',
        })


@extend_schema(request=Verify2FASerializer, responses={200: None})
class Verify2FAView(APIView):
    """POST /api/v1/auth/2fa/verify/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = Verify2FASerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'success': False, 'data': None, 'error': ' | '.join(f'{k}: {v[0]}' for k,v in serializer.errors.items()), 'pagination': None},
                status=status.HTTP_400_BAD_REQUEST
            )
        if request.user.enable_2fa(serializer.validated_data['totp_code']):
            return success_response(message='2FA enabled successfully.')
        return Response(
            {'success': False, 'data': None, 'error': 'Invalid TOTP code.', 'pagination': None},
            status=status.HTTP_400_BAD_REQUEST
        )


@extend_schema(request=Verify2FASerializer, responses={200: None})
class Disable2FAView(APIView):
    """POST /api/v1/auth/2fa/disable/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not request.user.verify_totp(request.data.get('totp_code', '')):
            return Response(
                {'success': False, 'data': None, 'error': 'Invalid TOTP code.', 'pagination': None},
                status=status.HTTP_400_BAD_REQUEST
            )
        request.user.is_2fa_enabled = False
        request.user.totp_secret = ''
        request.user.save(update_fields=['is_2fa_enabled', 'totp_secret'])
        return success_response(message='2FA disabled.')


@extend_schema(request=KYCUploadSerializer, responses={200: None})
class KYCUploadView(APIView):
    """POST /api/v1/auth/kyc/upload/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role != 'seller':
            return Response(
                {'success': False, 'data': None,
                 'error': 'Only sellers can submit KYC.', 'pagination': None},
                status=status.HTTP_403_FORBIDDEN
            )
        serializer = KYCUploadSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'success': False, 'data': None, 'error': ' | '.join(f'{k}: {v[0]}' for k,v in serializer.errors.items()), 'pagination': None},
                status=status.HTTP_400_BAD_REQUEST
            )
        document = serializer.validated_data['document']
        doc_type = serializer.validated_data['document_type']
        upload_kyc_to_s3.delay(str(request.user.id), document.read(), document.name, doc_type)
        request.user.kyc_status = 'pending'
        request.user.kyc_submitted_at = timezone.now()
        request.user.save(update_fields=['kyc_status', 'kyc_submitted_at'])
        return success_response(
            data={'kyc_status': 'pending'},
            message='KYC submitted. You will be notified once reviewed.',
        )


@extend_schema(request=None, responses={200: None})
class KYCStatusView(APIView):
    """GET /api/v1/seller/kyc/status/"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        signed_url = request.user.get_kyc_signed_url() if request.user.kyc_document_url else None
        return success_response(data={
            'kyc_status': request.user.kyc_status,
            'kyc_submitted_at': request.user.kyc_submitted_at,
            'kyc_reviewed_at': request.user.kyc_reviewed_at,
            'rejection_reason': request.user.kyc_rejection_reason,
            'document_url': signed_url,
        })


@extend_schema(request=PasswordResetRequestSerializer, responses={200: None})
class PasswordResetRequestView(APIView):
    """POST /api/v1/auth/password/reset/"""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'success': False, 'data': None, 'error': ' | '.join(f'{k}: {v[0]}' for k,v in serializer.errors.items()), 'pagination': None},
                status=status.HTTP_400_BAD_REQUEST
            )
        email = serializer.validated_data['email']
        try:
            user = CustomUser.objects.get(email=email, is_active=True)
            # Google/OAuth users ke liye password reset allow nahi
            if user.auth_provider == 'google':
                return Response({
                    'success': False,
                    'data': None,
                    'error': 'This account uses Google Sign-In. Please login with Google instead.',
                    'pagination': None
                }, status=400)
            # Rate limit - max 3 requests per hour
            from django.core.cache import cache
            rate_key = get_rate_limit_key(request, 'password_reset')
            count = cache.get(rate_key, 0)
            if count >= 3:
                pass  # Silent fail - security
            else:
                cache.set(rate_key, count + 1, timeout=3600)
                import random
                # Invalidate all previous unused OTPs for this user
                PasswordResetToken.objects.filter(user=user, is_used=False).update(is_used=True)
                otp = str(random.randint(100000, 999999))
                token = PasswordResetToken.objects.create(user=user, otp=otp)
                send_password_reset_email.delay(str(user.id), str(token.token), otp)
        except CustomUser.DoesNotExist:
            pass
        # Always return same message — prevents email enumeration
        return success_response(
            message='If an account with that email exists, a reset link has been sent.'
        )


@extend_schema(request=PasswordResetConfirmSerializer, responses={200: None})
class PasswordResetVerifyOtpView(APIView):
    """POST /api/v1/auth/password/reset/verify-otp/ — verify OTP only"""
    permission_classes = [AllowAny]
    def post(self, request):
        otp = request.data.get('otp', '').strip()
        if not otp or len(otp) != 6 or not otp.isdigit():
            return Response({'success': False, 'data': None, 'error': 'Enter a valid 6-digit OTP.', 'pagination': None}, status=400)
        from django.core.cache import cache
        from .models import PasswordResetToken
        # Use existing rate limit system - consistent with login
        otp_key = get_rate_limit_key(request, 'otp_verify')
        attempts = cache.get(otp_key, 0)
        if attempts >= 5:
            return Response({'success': False, 'data': None, 'error': 'Too many attempts. Try again in 15 minutes.', 'pagination': None}, status=429)
        try:
            token = PasswordResetToken.objects.get(otp=otp, is_used=False)
            if token.is_expired:
                return Response({'success': False, 'data': None, 'error': 'OTP has expired. Request a new one.', 'pagination': None}, status=400)
            # Success - just validate, don't mark used yet (confirm will do that)
            cache.delete(otp_key)
            return Response({'success': True, 'data': None, 'error': None, 'pagination': None})
        except PasswordResetToken.DoesNotExist:
            new_attempts = attempts + 1
            cache.set(otp_key, new_attempts, timeout=900)
            remaining = 5 - new_attempts
            if remaining <= 0:
                return Response({'success': False, 'data': None, 'error': 'Too many attempts. Try again in 15 minutes.', 'pagination': None}, status=429)
            return Response({'success': False, 'data': None, 'error': f'Invalid OTP. {remaining} attempts remaining.', 'pagination': None}, status=400)

class PasswordResetConfirmView(APIView):
    """POST /api/v1/auth/password/reset/confirm/"""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'success': False, 'data': None, 'error': ' | '.join(f'{k}: {v[0]}' for k,v in serializer.errors.items()), 'pagination': None},
                status=status.HTTP_400_BAD_REQUEST
            )
        reset_token = PasswordResetToken.objects.get(otp=serializer.validated_data['otp'], is_used=False)
        if reset_token.is_expired:
            return Response({'success': False, 'data': None, 'error': 'OTP has expired. Request a new one.', 'pagination': None}, status=400)
        user = reset_token.user
        # Mark OTP used FIRST — prevent reuse even if password check fails
        reset_token.is_used = True
        reset_token.save(update_fields=['is_used'])
        # Block same password
        if user.check_password(serializer.validated_data['new_password']):
            return Response({'success': False, 'data': None, 'error': 'New password cannot be same as your current password.', 'pagination': None}, status=400)
        user.set_password(serializer.validated_data['new_password'])
        user.save()

        # FIX 5: Invalidate ALL active sessions after password reset
        _invalidate_all_sessions(user)

        return success_response(message='Password reset. Please log in with your new password.')


@extend_schema(request=ChangePasswordSerializer, responses={200: None})
class ChangePasswordView(APIView):
    """POST /api/v1/auth/password/change/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
        if not serializer.is_valid():
            return Response(
                {'success': False, 'data': None, 'error': ' | '.join(f'{k}: {v[0]}' for k,v in serializer.errors.items()), 'pagination': None},
                status=status.HTTP_400_BAD_REQUEST
            )
        request.user.set_password(serializer.validated_data['new_password'])
        request.user.save()
        # Also invalidate all sessions on password change
        _invalidate_all_sessions(request.user)
        return success_response(message='Password changed. Please log in again.')


@extend_schema(request=None, responses={200: None})
class DeleteAccountView(APIView):
    """DELETE /api/v1/auth/account/ — GDPR account deletion."""
    permission_classes = [IsAuthenticated]

    def delete(self, request):
        request.user.is_active = False
        request.user.save()
        request.user.request_pii_wipe()
        _invalidate_all_sessions(request.user)
        async_pii_wipe.apply_async(
            args=[str(request.user.id)],
            countdown=30 * 24 * 3600,
        )
        return success_response(message='Account deletion scheduled. PII wiped within 30 days.')


class AddressListCreateView(APIView):
    """GET/POST /api/v1/auth/addresses/"""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = UserAddress.objects.filter(user=request.user).order_by("-is_default", "-created_at")
        data = UserAddressSerializer(qs, many=True).data
        return Response({"success": True, "data": list(data), "error": None, "pagination": None})

    def post(self, request):
        if UserAddress.objects.filter(user=request.user).count() >= 10:
            return Response({"success": False, "data": None, "error": "Maximum 10 addresses allowed.", "pagination": None}, status=400)
        ser = UserAddressSerializer(data=request.data, context={"request": request})
        if ser.is_valid():
            ser.save(user=request.user)
            return Response({"success": True, "data": ser.data, "error": None, "pagination": None}, status=201)
        msg = " | ".join(f"{k}: {v[0]}" for k, v in ser.errors.items())
        return Response({"success": False, "data": None, "error": msg, "pagination": None}, status=400)


class AddressDetailView(APIView):
    """GET/PATCH/DELETE /api/v1/auth/addresses/{id}/"""
    permission_classes = [IsAuthenticated]

    def get_object(self, request, pk):
        try:
            return UserAddress.objects.get(pk=pk, user=request.user)
        except UserAddress.DoesNotExist:
            return None

    def get(self, request, pk):
        obj = self.get_object(request, pk)
        if not obj:
            return Response({"success": False, "data": None, "error": "Address not found.", "pagination": None}, status=404)
        return Response({"success": True, "data": UserAddressSerializer(obj).data, "error": None, "pagination": None})

    def patch(self, request, pk):
        obj = self.get_object(request, pk)
        if not obj:
            return Response({"success": False, "data": None, "error": "Address not found.", "pagination": None}, status=404)
        ser = UserAddressSerializer(obj, data=request.data, partial=True, context={"request": request})
        if ser.is_valid():
            ser.save()
            return Response({"success": True, "data": ser.data, "error": None, "pagination": None})
        msg = " | ".join(f"{k}: {v[0]}" for k, v in ser.errors.items())
        return Response({"success": False, "data": None, "error": msg, "pagination": None}, status=400)

    def delete(self, request, pk):
        obj = self.get_object(request, pk)
        if not obj:
            return Response({"success": False, "data": None, "error": "Address not found.", "pagination": None}, status=404)
        obj.delete()
        return Response({"success": True, "data": None, "error": None, "pagination": None})


@extend_schema(request=UserAddressSerializer, responses={201: None})
class DeviceRegisterView(APIView):
    """POST /api/v1/auth/devices/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        fcm_token = request.data.get('fcm_token', '').strip()
        platform = request.data.get('platform', 'android')
        device_id = request.data.get('device_id', '')

        if not fcm_token:
            return Response(
                {'success': False, 'error': 'fcm_token is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from .models import UserDevice
        device, created = UserDevice.objects.update_or_create(
            fcm_token=fcm_token,
            defaults={
                'user': request.user,
                'platform': platform,
                'device_id': device_id,
                'is_active': True,
            },
        )
        return Response(
            {'success': True, 'created': created},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


@extend_schema(request=None, responses={200: None})
class DeviceUnregisterView(APIView):
    """DELETE /api/v1/auth/devices/"""
    permission_classes = [IsAuthenticated]

    def delete(self, request):
        from .models import UserDevice
        fcm_token = request.data.get('fcm_token', '').strip()
        if fcm_token:
            UserDevice.objects.filter(
                user=request.user, fcm_token=fcm_token
            ).update(is_active=False)
        return Response({'success': True})


class LocaleView(APIView):
    """GET /api/v1/auth/locale/<lang>/ — serve translation JSON for frontend i18n."""
    permission_classes = [AllowAny]

    SUPPORTED = {'en', 'ur', 'ar', 'hi', 'zh', 'fr', 'de', 'es', 'tr', 'ms'}

    def get(self, request, lang):
        import json, os
        lang = lang.lower()
        if lang not in self.SUPPORTED:
            return Response(
                {'success': False, 'data': None, 'error': f'Language "{lang}" not supported. Supported: {sorted(self.SUPPORTED)}', 'pagination': None},
                status=400
            )
        locale_path = os.path.join(settings.BASE_DIR, 'locale', f'{lang}.json')
        try:
            with open(locale_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return Response({'success': True, 'data': {'lang': lang, 'translations': data}, 'error': None, 'pagination': None})
        except FileNotFoundError:
            return Response({'success': False, 'data': None, 'error': 'Locale file not found.', 'pagination': None}, status=404)

from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def heartbeat(request):
    from apps.users.models import CustomUser
    CustomUser.objects.filter(id=request.user.id).update(last_active=timezone.now())
    return Response({'success': True})
