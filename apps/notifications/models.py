"""MarketHub Notification Models."""
from django.db import models
from django.conf import settings


class Notification(models.Model):
    EVENT_ORDER_PLACED      = 'ORDER_PLACED'
    EVENT_ORDER_CONFIRMED   = 'ORDER_CONFIRMED'
    EVENT_ORDER_SHIPPED     = 'ORDER_SHIPPED'
    EVENT_ORDER_DELIVERED   = 'ORDER_DELIVERED'
    EVENT_ORDER_CANCELLED   = 'ORDER_CANCELLED'
    EVENT_RETURN_REQUESTED  = 'RETURN_REQUESTED'
    EVENT_REFUND_PROCESSED  = 'REFUND_PROCESSED'
    EVENT_LOW_STOCK_ALERT   = 'LOW_STOCK_ALERT'
    EVENT_PAYOUT_PROCESSED  = 'PAYOUT_PROCESSED'
    EVENT_KYC_APPROVED      = 'KYC_APPROVED'
    EVENT_KYC_REJECTED      = 'KYC_REJECTED'
    EVENT_REVIEW_REPLY      = 'REVIEW_REPLY'
    EVENT_PROMO_ANNOUNCEMENT = 'PROMO_ANNOUNCEMENT'

    EVENT_CHOICES = [
        (EVENT_ORDER_PLACED,       'Order Placed'),
        (EVENT_ORDER_CONFIRMED,    'Order Confirmed'),
        (EVENT_ORDER_SHIPPED,      'Order Shipped'),
        (EVENT_ORDER_DELIVERED,    'Order Delivered'),
        (EVENT_ORDER_CANCELLED,    'Order Cancelled'),
        (EVENT_RETURN_REQUESTED,   'Return Requested'),
        (EVENT_REFUND_PROCESSED,   'Refund Processed'),
        (EVENT_LOW_STOCK_ALERT,    'Low Stock Alert'),
        (EVENT_PAYOUT_PROCESSED,   'Payout Processed'),
        (EVENT_KYC_APPROVED,       'KYC Approved'),
        (EVENT_KYC_REJECTED,       'KYC Rejected'),
        (EVENT_REVIEW_REPLY,       'Review Reply'),
        (EVENT_PROMO_ANNOUNCEMENT, 'Promo Announcement'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications'
    )
    type       = models.CharField(max_length=30, choices=EVENT_CHOICES)
    title      = models.CharField(max_length=200)
    body       = models.TextField()
    is_read    = models.BooleanField(default=False, db_index=True)
    deep_link  = models.CharField(max_length=500, blank=True)
    image_url  = models.URLField(max_length=1000, blank=True, default='')
    metadata   = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Notification'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_read'], name='notif_user_read_idx'),
        ]

    def __str__(self):
        return f'[{self.type}] {self.title} -> {self.user.email}'
