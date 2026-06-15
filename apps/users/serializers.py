"""
MarketHub User Serializers.
Registration, login, profile update, 2FA, KYC, addresses.
"""
import re
from django.contrib.auth import authenticate
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken
from .models import CustomUser, SellerProfile, UserAddress, EmailVerificationToken, PasswordResetToken


class PasswordStrengthMixin:
    """Mixin to validate password strength."""

    def validate_password(self, value):
        if len(value) < 8:
            raise serializers.ValidationError('Password must be at least 8 characters.')
        if not re.search(r'[A-Z]', value):
            raise serializers.ValidationError('Password must contain at least one uppercase letter.')
        if not re.search(r'\d', value):
            raise serializers.ValidationError('Password must contain at least one digit.')
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', value):
            raise serializers.ValidationError('Password must contain at least one special character.')
        return value


class RegisterSerializer(PasswordStrengthMixin, serializers.ModelSerializer):
    """User registration serializer."""
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)

    class Meta:
        model = CustomUser
        fields = ('email', 'password', 'password_confirm', 'display_name', 'role')
        extra_kwargs = {
            'role': {'required': False, 'default': 'buyer'},
        }

    def validate(self, attrs):
        if attrs['password'] != attrs.pop('password_confirm'):
            raise serializers.ValidationError({'password': 'Passwords do not match.'})
        return attrs

    def create(self, validated_data):
        user = CustomUser.objects.create_user(
            email=validated_data['email'],
            password=validated_data['password'],
            display_name=validated_data.get('display_name', ''),
            role=validated_data.get('role', 'buyer') if validated_data.get('role') in ['buyer', 'seller'] else 'buyer',
        )
        return user


class LoginSerializer(serializers.Serializer):
    """Login serializer - returns JWT tokens."""
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    totp_code = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        email = attrs.get('email')
        password = attrs.get('password')
        totp_code = attrs.get('totp_code', '')

        user = authenticate(request=self.context.get('request'), username=email, password=password)

        if not user:
            raise serializers.ValidationError('Invalid email or password.')

        if not user.is_active:
            raise serializers.ValidationError('This account has been deactivated.')

        if not user.is_verified:
            raise serializers.ValidationError('Please verify your email address first.')

        # Check if account is locked
        if user.locked_until and user.locked_until > timezone.now():
            raise serializers.ValidationError(
                f'Account temporarily locked. Try again after {user.locked_until.strftime("%H:%M UTC")}'
            )

        # 2FA check
        if user.is_2fa_enabled:
            if not totp_code:
                raise serializers.ValidationError({
                    'requires_2fa': True,
                    'message': '2FA code required.'
                })
            if not user.verify_totp(totp_code):
                raise serializers.ValidationError('Invalid 2FA code.')

        attrs['user'] = user
        return attrs


class UserProfileSerializer(serializers.ModelSerializer):
    """Full user profile serializer."""
    has_seller_profile = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = (
            'id', 'email', 'display_name', 'avatar_url', 'role',
            'is_verified', 'is_2fa_enabled', 'kyc_status', 'language', 'font_size', 'high_contrast', 'screen_reader', 'reduce_motion',
            'created_at', 'has_seller_profile', 'auth_provider',
        )
        read_only_fields = ('id', 'email', 'role', 'is_verified', 'kyc_status', 'created_at', 'auth_provider')

    def get_has_seller_profile(self, obj):
        return hasattr(obj, 'seller_profile')


class UpdateProfileSerializer(serializers.ModelSerializer):
    """Update user profile fields."""
    class Meta:
        model = CustomUser
        fields = ('display_name', 'avatar_url', 'language', 'font_size', 'high_contrast', 'screen_reader', 'reduce_motion')


class ChangePasswordSerializer(PasswordStrengthMixin, serializers.Serializer):
    """Change password - requires current password."""
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, max_length=128)
    confirm_password = serializers.CharField(write_only=True, max_length=128)

    def validate_current_password(self, value):
        user = self.context['request'].user
        if not user.check_password(value):
            raise serializers.ValidationError('Current password is incorrect.')
        return value

    def validate(self, attrs):
        if attrs['new_password'] != attrs['confirm_password']:
            raise serializers.ValidationError({'new_password': 'New passwords do not match.'})
        self.validate_password(attrs['new_password'])
        return attrs


class Enable2FASerializer(serializers.Serializer):
    """Step 1: Request 2FA setup - returns QR code."""
    pass  # No input needed


class Verify2FASerializer(serializers.Serializer):
    """Step 2: Verify TOTP code to enable 2FA."""
    totp_code = serializers.CharField(max_length=6, min_length=6)


class KYCUploadSerializer(serializers.Serializer):
    """Upload KYC document to private S3."""
    document = serializers.FileField()
    document_type = serializers.ChoiceField(choices=['cnic', 'passport', 'driving_license'])


class PasswordResetRequestSerializer(serializers.Serializer):
    """Request password reset email."""
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(PasswordStrengthMixin, serializers.Serializer):
    """Confirm password reset with OTP."""
    otp = serializers.CharField(max_length=6)
    new_password = serializers.CharField(write_only=True, max_length=128)
    confirm_password = serializers.CharField(write_only=True, max_length=128)

    def validate(self, attrs):
        if attrs['new_password'] != attrs['confirm_password']:
            raise serializers.ValidationError({'new_password': 'Passwords do not match.'})
        self.validate_password(attrs['new_password'])

        try:
            reset_token = PasswordResetToken.objects.get(otp=attrs['otp'], is_used=False)
        except PasswordResetToken.DoesNotExist:
            raise serializers.ValidationError({'otp': 'Invalid or expired OTP.'})


        return attrs


class UserAddressSerializer(serializers.ModelSerializer):
    """User address book serializer."""
    class Meta:
        model = UserAddress
        fields = ('id', 'label', 'street', 'city', 'state', 'country', 'full_name', 'postal_code', 'phone', 'is_default')

    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)


class SellerProfileSerializer(serializers.ModelSerializer):
    """Seller profile details."""
    class Meta:
        model = SellerProfile
        fields = (
            'id', 'store_name', 'store_description', 'store_logo_url',
            'rating_avg', 'reputation_score', 'total_sales', 'total_revenue',
            'response_rate', 'return_rate', 'is_featured',
        )
        read_only_fields = ('rating_avg', 'reputation_score', 'total_sales', 'total_revenue', 'response_rate', 'return_rate', 'is_featured')
