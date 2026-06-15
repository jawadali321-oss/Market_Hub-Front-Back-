"""MarketHub Payment Serializers."""
from decimal import Decimal
from rest_framework import serializers
from .models import Payment, Escrow, WebhookLog, Invoice, Payout, SavedPaymentMethod


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ['id', 'order', 'gateway', 'gateway_ref', 'amount', 'currency',
                  'status', 'metadata', 'created_at']
        read_only_fields = ['id', 'created_at']


class EscrowSerializer(serializers.ModelSerializer):
    class Meta:
        model = Escrow
        fields = ['id', 'amount', 'currency', 'status',
                  'release_scheduled_at', 'released_at']


class InvoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invoice
        fields = ['id', 'invoice_number', 'pdf_url', 'created_at']


class PayoutSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payout
        fields = ['id', 'amount', 'currency', 'gateway', 'gateway_ref',
                  'status', 'scheduled_date', 'processed_at']


class SavedPaymentMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavedPaymentMethod
        fields = ['id', 'stripe_payment_method_id', 'card_brand', 'card_last4', 'card_exp_month', 'card_exp_year',
                  'is_default', 'created_at']
        read_only_fields = ['id', 'last4', 'brand', 'created_at']


class AddPaymentMethodSerializer(serializers.Serializer):
    payment_method_id = serializers.CharField(max_length=200)
    set_as_default = serializers.BooleanField(default=False)
