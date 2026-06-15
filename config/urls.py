"""
MarketHub URL Configuration.
All API endpoints live under /api/v1/.
Swagger at /api/docs/.
Health at /api/health/.
Metrics at /metrics.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
    SpectacularRedocView,
)
from config.health_views import health_check, readiness_check, metrics_view

urlpatterns = [
    # Admin
    path('mh-internal-admin-x7k2/', admin.site.urls),  # FIX 19: non-default admin URL

    # Health & Metrics
    path('api/health/', health_check, name='health-check'),
    path('api/ready/', readiness_check, name='readiness-check'),
    path('metrics', metrics_view, name='prometheus-metrics'),

    # API Schema — DEBUG only (see bottom of file)

    # API v1
    path('api/v1/auth/', include('apps.users.urls')),
    path('api/v1/', include('apps.products.urls')),
    path('api/v1/', include('apps.orders.urls')),
    path('api/v1/', include('apps.payments.urls')),
    path('api/v1/seller/', include('apps.seller.urls')),
    path('api/v1/', include('apps.logistics.urls')),
    path('api/v1/', include('apps.reviews.urls')),
    path('api/v1/', include('apps.notifications.urls')),
    path('api/v1/admin/', include('apps.admin_panel.urls')),
    path('api/v1/chat/conversations/', include('apps.chat.urls')),
    path('api/v1/banners/', __import__('apps.admin_panel.views', fromlist=['PublicBannerView']).PublicBannerView.as_view()),
    path('api/v1/banners/<int:banner_id>/click/', __import__('apps.admin_panel.views', fromlist=['BannerClickView']).BannerClickView.as_view()),
    path('api/v1/admin/banners/<int:banner_id>/stats/', __import__('apps.admin_panel.views', fromlist=['BannerStatsView']).BannerStatsView.as_view()),
]

if settings.DEBUG:
    urlpatterns += [
        path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
        path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
        path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
    ]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
