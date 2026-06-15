"""URL patterns for the users app."""
from django.urls import path
from . import views
from .views import DeviceRegisterView, DeviceUnregisterView
from .oauth_views import GoogleOAuthInitView, GoogleOAuthCallbackView

urlpatterns = [
    path("heartbeat/", views.heartbeat, name="heartbeat"),
    # Auth
    path('register/', views.RegisterView.as_view(), name='auth-register'),
    path('login/', views.LoginView.as_view(), name='auth-login'),
    path('logout/', views.LogoutView.as_view(), name='auth-logout'),
    path('token/refresh/', views.TokenRefreshView.as_view(), name='token-refresh'),

    # Profile
    path('me/', views.ProfileView.as_view(), name='auth-me'),

    # Email verification
    path('verify-email/<uuid:token>/', views.VerifyEmailView.as_view(), name='verify-email'),

    # 2FA
    path('2fa/enable/', views.Enable2FAView.as_view(), name='2fa-enable'),
    path('2fa/verify/', views.Verify2FAView.as_view(), name='2fa-verify'),
    path('2fa/disable/', views.Disable2FAView.as_view(), name='2fa-disable'),

    # KYC
    path('kyc/upload/', views.KYCUploadView.as_view(), name='kyc-upload'),
    path('kyc/status/', views.KYCStatusView.as_view(), name='kyc-status'),

    # Password
    path('password/reset/', views.PasswordResetRequestView.as_view(), name='password-reset-request'),
    path('password/reset/confirm/', views.PasswordResetConfirmView.as_view(), name='password-reset-confirm'),
    path('password/reset/verify-otp/', views.PasswordResetVerifyOtpView.as_view(), name='password-reset-verify-otp'),
    path('password/change/', views.ChangePasswordView.as_view(), name='password-change'),

    # Account
    path('account/', views.DeleteAccountView.as_view(), name='account-delete'),

    # Addresses
    path('addresses/', views.AddressListCreateView.as_view(), name='address-list'),
    path('addresses/<int:pk>/', views.AddressDetailView.as_view(), name='address-detail'),

    # FCM Device registration
    path('devices/', DeviceRegisterView.as_view(), name='device-register'),
    path('devices/unregister/', DeviceUnregisterView.as_view(), name='device-unregister'),
    path('locale/<str:lang>/', views.LocaleView.as_view(), name='locale'),

    # OAuth
    path('oauth/google/', GoogleOAuthInitView.as_view(), name='oauth-google-init'),
    path('oauth/google/callback/', GoogleOAuthCallbackView.as_view(), name='oauth-google-callback'),
]
