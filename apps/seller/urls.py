"""
Seller dashboard URL configuration.
All routes mounted at /api/v1/seller/ in config/urls.py.
"""
from django.urls import path
from . import views
from .heatmap_views import GeographicHeatmapView

urlpatterns = [
    path('dashboard/', views.DashboardView.as_view(), name='seller-dashboard'),
    path('analytics/', views.AnalyticsView.as_view(), name='seller-analytics'),
    path('inventory/', views.InventoryView.as_view(), name='seller-inventory'),
    path('payouts/', views.PayoutListView.as_view(), name='seller-payouts'),
    path('kyc/status/', views.KYCStatusView.as_view(), name='seller-kyc-status'),
    path('kyc/upload/', views.KYCUploadView.as_view(), name='seller-kyc-upload'),
    path('shipments/', views.ShipmentCreateView.as_view(), name='seller-shipments'),
    # FR-SELL-017: Buyer geographic heatmap
    path('heatmap/', GeographicHeatmapView.as_view(), name='seller-heatmap'),
]
