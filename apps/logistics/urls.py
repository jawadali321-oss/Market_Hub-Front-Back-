"""Logistics URL configuration."""
from django.urls import path
from . import views

urlpatterns = [
    path('logistics/webhook/<str:courier>/', views.CourierWebhookView.as_view(), name='courier-webhook'),
    path('logistics/rates/', views.ShippingRateView.as_view(), name='shipping-rates'),
    path('seller/shipments/', views.ShipmentCreateView.as_view(), name='shipment-create'),
]
