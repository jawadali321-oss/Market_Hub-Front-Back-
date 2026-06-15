"""
MarketHub Order Serializers.
"""
from rest_framework import serializers
from .models import Cart, CartItem, Coupon, Order, OrderItem, ReturnRequest
from apps.products.serializers import ProductListSerializer, ProductVariantSerializer


class CartItemSerializer(serializers.ModelSerializer):
    product_title = serializers.CharField(source='product.title', read_only=True)
    product_image = serializers.CharField(source='product.primary_image', read_only=True)
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    sku = serializers.CharField(source='variant.sku', read_only=True, allow_null=True)

    class Meta:
        model = CartItem
        fields = ['id', 'product', 'product_title', 'product_image', 'variant', 'sku',
                  'quantity', 'unit_price', 'subtotal']

    def validate_quantity(self, value):
        if value < 1:
            raise serializers.ValidationError("Quantity must be at least 1.")
        if value > 999:
            raise serializers.ValidationError("Quantity cannot exceed 999.")
        return value


class CartItemWriteSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    variant_id = serializers.UUIDField(required=False, allow_null=True)
    quantity = serializers.IntegerField(min_value=1, max_value=999)


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    item_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Cart
        fields = ['id', 'items', 'total', 'item_count', 'updated_at']


class CouponValidateSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=50)
    order_total = serializers.DecimalField(max_digits=12, decimal_places=2)


class OrderItemSerializer(serializers.ModelSerializer):
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = OrderItem
        fields = ['id', 'product', 'variant', 'quantity', 'unit_price',
                  'subtotal', 'seller_id', 'product_snapshot']


class OrderListSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    item_count = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = ['id', 'status', 'total_amount', 'currency', 'item_count', 'items', 'created_at', 'confirmed_at', 'shipped_at', 'delivered_at', 'cancelled_at']

    def get_item_count(self, obj):
        return obj.items.count()


class OrderDetailSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    coupon_code = serializers.CharField(source='coupon.code', read_only=True, allow_null=True)
    shipment = serializers.SerializerMethodField()
    payment_method = serializers.SerializerMethodField()
    def get_shipment(self, obj):
        s = getattr(obj, "shipment", None)
        if not s: return None
        return {"tracking_number": s.tracking_number, "courier": s.courier, "status": s.status}
    def get_payment_method(self, obj):
        return "stripe" if obj.payment_intent_id else "cod"

    class Meta:
        model = Order
        fields = [
            'id', 'status', 'subtotal', 'shipping_cost', 'discount_amount',
            'tax_amount', 'total_amount', 'currency', 'shipping_address',
            'payment_intent_id', 'payment_method', 'coupon_code', 'items',
            'shipment',             'created_at', 'confirmed_at', 'shipped_at', 'delivered_at', 'cancelled_at'
        ]


class CheckoutSerializer(serializers.Serializer):
    shipping_address = serializers.DictField(required=True)
    coupon_code = serializers.CharField(required=False, allow_blank=True)
    currency = serializers.CharField(default='PKR', max_length=3)
    # BUG-F FIX: expose shipping_cost and tax_amount so the view reads them from
    # the validated request instead of hardcoding tax to 0.
    payment_method = serializers.ChoiceField(choices=['cod', 'stripe', 'paypal'], default='cod')
    shipping_cost = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, default=0, min_value=0)
    tax_amount = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, default=0, min_value=0)

    def validate_shipping_address(self, value):
        required = ['street', 'city', 'country', 'postal_code']
        for field in required:
            if not value.get(field):
                raise serializers.ValidationError(f"'{field}' is required in shipping_address.")
        return value


class OrderStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Order.STATUS_CHOICES)

    def validate_status(self, value):
        order = self.context.get('order')
        if order and not order.can_transition_to(value):
            raise serializers.ValidationError(
                f"Cannot transition from '{order.status}' to '{value}'."
            )
        return value


class ReturnRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReturnRequest
        fields = ['id', 'order', 'reason', 'evidence_urls', 'status', 'created_at']
        read_only_fields = ['id', 'status', 'created_at']
