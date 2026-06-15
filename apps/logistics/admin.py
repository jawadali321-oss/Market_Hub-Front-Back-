"""Django admin for Logistics."""
from django.contrib import admin
from .models import Shipment, CourierWebhookLog


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin):
    list_display = ('id', 'order', 'courier', 'tracking_number', 'status',
                    'estimated_delivery', 'actual_delivery')
    list_filter = ('courier', 'status')
    search_fields = ('tracking_number', 'order__id')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(CourierWebhookLog)
class CourierWebhookLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'courier', 'tracking_number', 'processed', 'received_at')
    list_filter = ('courier', 'processed')
    search_fields = ('tracking_number',)
