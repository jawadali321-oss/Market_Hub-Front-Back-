"""
MarketHub Logistics Models.
Shipment, CourierWebhookLog.
"""
import uuid
from django.db import models
from django.conf import settings


class Shipment(models.Model):
    COURIER_TCS = 'tcs'
    COURIER_LEOPARDS = 'leopards'
    COURIER_FEDEX = 'fedex'
    COURIER_CHOICES = [
        (COURIER_TCS, 'TCS'),
        (COURIER_LEOPARDS, 'Leopards'),
        (COURIER_FEDEX, 'FedEx'),
    ]

    STATUS_CREATED = 'Created'
    STATUS_PICKED_UP = 'PickedUp'
    STATUS_IN_TRANSIT = 'InTransit'
    STATUS_OUT_FOR_DELIVERY = 'OutForDelivery'
    STATUS_DELIVERED = 'Delivered'
    STATUS_FAILED = 'Failed'
    STATUS_RETURNED = 'Returned'
    STATUS_CHOICES = [
        (STATUS_CREATED, 'Created'),
        (STATUS_PICKED_UP, 'Picked Up'),
        (STATUS_IN_TRANSIT, 'In Transit'),
        (STATUS_OUT_FOR_DELIVERY, 'Out for Delivery'),
        (STATUS_DELIVERED, 'Delivered'),
        (STATUS_FAILED, 'Failed'),
        (STATUS_RETURNED, 'Returned'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.OneToOneField(
        'orders.Order', on_delete=models.PROTECT, related_name='shipment'
    )
    courier = models.CharField(max_length=20, choices=COURIER_CHOICES)
    tracking_number = models.CharField(max_length=100, db_index=True, blank=True)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default=STATUS_CREATED)
    waybill_url = models.URLField(blank=True)
    label_url = models.URLField(blank=True)
    estimated_delivery = models.DateField(null=True, blank=True)
    actual_delivery = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Shipment'

    def __str__(self):
        return f'{self.courier} {self.tracking_number} [{self.status}]'


class CourierWebhookLog(models.Model):
    courier = models.CharField(max_length=20)
    tracking_number = models.CharField(max_length=100, db_index=True)
    raw_payload = models.JSONField(default=dict)
    processed = models.BooleanField(default=False)
    error_message = models.TextField(blank=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Courier Webhook Log'
        indexes = [models.Index(fields=['courier', 'tracking_number'])]
