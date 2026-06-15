"""MarketHub Seller Dashboard Serializers."""
from decimal import Decimal
from rest_framework import serializers
from apps.products.models import Product
from apps.payments.models import Payout
from .models import CommissionConfig


class TopProductSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()
    units_sold = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=12, decimal_places=2)


class LowStockProductSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()
    stock = serializers.IntegerField()
    low_stock_threshold = serializers.IntegerField()


class DashboardSerializer(serializers.Serializer):
    revenue_today = serializers.DecimalField(max_digits=12, decimal_places=2)
    revenue_week = serializers.DecimalField(max_digits=12, decimal_places=2)
    revenue_month = serializers.DecimalField(max_digits=12, decimal_places=2)
    orders_today = serializers.IntegerField()
    pending_orders = serializers.IntegerField()
    top_5_products = TopProductSerializer(many=True)
    low_stock_alerts = LowStockProductSerializer(many=True)


class AnalyticsSerializer(serializers.Serializer):
    date = serializers.DateField()
    revenue = serializers.DecimalField(max_digits=12, decimal_places=2)
    order_count = serializers.IntegerField()


class InventoryProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ['id', 'title', 'stock', 'is_active', 'price', 'currency']


class PayoutSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payout
        fields = ['id', 'amount', 'currency', 'gateway', 'status',
                  'scheduled_date', 'processed_at']


class CommissionConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = CommissionConfig
        fields = ['id', 'category', 'rate', 'effective_date']


class KYCUploadSerializer(serializers.Serializer):
    document = serializers.FileField()
    document_type = serializers.ChoiceField(
        choices=['cnic_front', 'cnic_back', 'passport', 'business_license']
    )
