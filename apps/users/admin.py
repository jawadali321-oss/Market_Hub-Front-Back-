"""Admin configuration for the users app."""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _
from .models import CustomUser, SellerProfile, UserAddress, EmailVerificationToken


@admin.register(CustomUser)
class CustomUserAdmin(BaseUserAdmin):
    list_display = ('email', 'display_name', 'role', 'is_verified', 'kyc_status', 'is_active', 'created_at')
    list_filter = ('role', 'is_verified', 'kyc_status', 'is_active', 'is_2fa_enabled')
    search_fields = ('email', 'display_name')
    ordering = ('-created_at',)
    readonly_fields = ('id', 'created_at', 'updated_at', 'last_login')

    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        (_('Personal Info'), {'fields': ('display_name', 'avatar_url', 'language')}),
        (_('Role & Status'), {'fields': ('role', 'is_active', 'is_verified', 'is_staff', 'is_superuser')}),
        (_('2FA'), {'fields': ('is_2fa_enabled', 'totp_secret')}),
        (_('KYC'), {'fields': ('kyc_status', 'kyc_document_url', 'kyc_submitted_at', 'kyc_reviewed_at', 'kyc_rejection_reason')}),
        (_('Security'), {'fields': ('login_attempts', 'locked_until')}),
        (_('Timestamps'), {'fields': ('id', 'created_at', 'updated_at', 'last_login')}),
    )

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'password1', 'password2', 'role'),
        }),
    )


@admin.register(SellerProfile)
class SellerProfileAdmin(admin.ModelAdmin):
    list_display = ('store_name', 'user', 'rating_avg', 'reputation_score', 'total_sales')
    search_fields = ('store_name', 'user__email')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(UserAddress)
class UserAddressAdmin(admin.ModelAdmin):
    list_display = ('user', 'label', 'city', 'country', 'is_default')
    list_filter = ('country', 'is_default')
    search_fields = ('user__email', 'city')
