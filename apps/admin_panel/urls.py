from django.urls import path
from . import views

urlpatterns = [
    path('users/',                    views.UserManagementView.as_view(), name='admin-users'),
    path('users/<uuid:user_id>/',     views.UserManagementView.as_view(), name='admin-user-detail'),
    path('kyc/',                      views.KYCQueueView.as_view(),       name='admin-kyc-list'),
    path('kyc/<uuid:user_id>/',       views.KYCQueueView.as_view(),       name='admin-kyc-review'),
    path('moderation/',               views.ContentModerationView.as_view(), name='admin-moderation'),
    path('commission/',               views.CommissionConfigView.as_view(),  name='admin-commission'),
    path('analytics/',                views.PlatformAnalyticsView.as_view(), name='admin-analytics'),
    path('disputes/',                 views.DisputeView.as_view(),         name='admin-disputes'),
    path('disputes/<int:dispute_id>/', views.DisputeView.as_view(),        name='admin-dispute-detail'),
    path('banners/',                  views.PromoBannerView.as_view(),     name='admin-banners'),
    path('banners/<int:banner_id>/',  views.PromoBannerView.as_view(),     name='admin-banner-detail'),
    path('coupons/',                  views.CouponManagementView.as_view(), name='admin-coupons'),
    path('coupons/<int:coupon_id>/',  views.CouponManagementView.as_view(), name='admin-coupon-detail'),
]
