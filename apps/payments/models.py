"""
MarketHub Payment Models.
Payment, Escrow (per-seller-per-order), WebhookLog, Invoice, Payout.
"""
import uuid
from django.db import models
from django.conf import settings


class Payment(models.Model):
    GATEWAY_STRIPE = 'stripe'
    GATEWAY_PAYPAL = 'paypal'
    GATEWAY_CHOICES = [(GATEWAY_STRIPE, 'Stripe'), (GATEWAY_PAYPAL, 'PayPal')]

    STATUS_PENDING = 'pending'
    STATUS_COMPLETED = 'completed'
    STATUS_FAILED = 'failed'
    STATUS_REFUNDED = 'refunded'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_COMPLETED, 'Completed'),
        (STATUS_FAILED, 'Failed'),
        (STATUS_REFUNDED, 'Refunded'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.OneToOneField(
        'orders.Order', on_delete=models.PROTECT, related_name='payment',
        null=True, blank=True
    )
    gateway = models.CharField(max_length=10, choices=GATEWAY_CHOICES)
    gateway_ref = models.CharField(max_length=200, unique=True, db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Payment'
        indexes = [models.Index(fields=['gateway', 'status'])]

    def __str__(self):
        return f'{self.gateway} {self.gateway_ref} [{self.status}]'


class Escrow(models.Model):
    """
    FIX 3: One Escrow record per seller per order.
    A multi-seller order creates one Escrow per unique seller in order items.
    This ensures each seller's funds are tracked and paid out independently.
    """
    STATUS_HELD = 'held'
    STATUS_RELEASED = 'released'
    STATUS_REFUNDED = 'refunded'
    STATUS_PAID = 'paid'
    STATUS_CHOICES = [
        (STATUS_HELD, 'Held'),
        (STATUS_RELEASED, 'Released'),
        (STATUS_REFUNDED, 'Refunded'),
        (STATUS_PAID, 'Paid'),
    ]

    payment = models.ForeignKey(
        Payment, on_delete=models.PROTECT, related_name='escrows'
    )
    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='escrows'
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_HELD)
    release_scheduled_at = models.DateTimeField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Escrow'
        unique_together = [('payment', 'seller')]
        indexes = [models.Index(fields=['seller', 'status'])]

    def __str__(self):
        return f'Escrow {self.id} seller={self.seller_id} [{self.status}]'


class WebhookLog(models.Model):
    """Idempotency log for incoming webhooks."""
    id = models.BigAutoField(primary_key=True)
    gateway = models.CharField(max_length=10)
    event_type = models.CharField(max_length=100)
    gateway_ref = models.CharField(max_length=200, db_index=True)
    payload = models.JSONField(default=dict)
    processed = models.BooleanField(default=False)
    error = models.TextField(blank=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Webhook Log'
        unique_together = [('gateway', 'event_type', 'gateway_ref')]
        indexes = [models.Index(fields=['gateway', 'processed'])]

    def __str__(self):
        return f'{self.gateway}/{self.event_type} {self.gateway_ref}'


class Invoice(models.Model):
    order = models.OneToOneField(
        'orders.Order', on_delete=models.PROTECT, related_name='invoice'
    )
    invoice_number = models.CharField(max_length=30, unique=True, db_index=True)
    pdf_url = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Invoice'

    def __str__(self):
        return self.invoice_number


class InvoiceCounter(models.Model):
    """Atomic counter for invoice number generation."""
    year = models.PositiveIntegerField(unique=True)
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = 'Invoice Counter'


class Payout(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_PROCESSING = 'processing'
    STATUS_COMPLETED = 'completed'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_COMPLETED, 'Completed'),
        (STATUS_FAILED, 'Failed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='payouts'
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    gateway = models.CharField(max_length=10, choices=Payment.GATEWAY_CHOICES)
    gateway_ref = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    scheduled_date = models.DateField()
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Payout'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['seller', 'status'])]

    def __str__(self):
        return f'Payout {self.id} to {self.seller_id} [{self.status}]'


class SavedPaymentMethod(models.Model):
    CARD = 'card'
    TYPE_CHOICES = [(CARD, 'Card')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='saved_payment_methods',
    )
    stripe_customer_id = models.CharField(max_length=100, blank=True, db_index=True)
    stripe_payment_method_id = models.CharField(max_length=100, unique=True, db_index=True)
    type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=CARD)
    card_brand = models.CharField(max_length=20, blank=True)
    card_last4 = models.CharField(max_length=4, blank=True)
    card_exp_month = models.PositiveSmallIntegerField(null=True, blank=True)
    card_exp_year = models.PositiveSmallIntegerField(null=True, blank=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Saved Payment Method'
        ordering = ['-is_default', '-created_at']
        indexes = [models.Index(fields=['buyer', 'is_default'])]

    def __str__(self):
        return f'{self.card_brand} ****{self.card_last4}'
