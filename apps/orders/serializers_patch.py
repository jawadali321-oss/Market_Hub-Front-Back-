import sys
f = open('/app/apps/orders/serializers.py').read()
old = '''    coupon_code = serializers.CharField(source=\'coupon.code\', read_only=True, allow_null=True)
    class Meta:
        model = Order
        fields = [
            \'id\', \'status\', \'subtotal\', \'shipping_cost\', \'discount_amount\',
            \'tax_amount\', \'total_amount\', \'currency\', \'shipping_address\',
            \'payment_intent_id\', \'coupon_code\', \'items\',
            \'created_at\', \'confirmed_at\', \'shipped_at\', \'delivered_at\', \'cancelled_at\'
        ]'''
new = '''    coupon_code = serializers.CharField(source=\'coupon.code\', read_only=True, allow_null=True)
    shipment = serializers.SerializerMethodField()
    payment_method = serializers.SerializerMethodField()
    def get_shipment(self, obj):
        s = getattr(obj, \'shipment\', None)
        if not s: return None
        return {\'tracking_number\': s.tracking_number, \'courier\': s.courier, \'status\': s.status}
    def get_payment_method(self, obj):
        return \'stripe\' if obj.payment_intent_id else \'cod\'
    class Meta:
        model = Order
        fields = [
            \'id\', \'status\', \'subtotal\', \'shipping_cost\', \'discount_amount\',
            \'tax_amount\', \'total_amount\', \'currency\', \'shipping_address\',
            \'payment_intent_id\', \'payment_method\', \'coupon_code\', \'items\',
            \'shipment\', \'created_at\', \'confirmed_at\', \'shipped_at\', \'delivered_at\', \'cancelled_at\'
        ]'''
result = f.replace(old, new)
open('/app/apps/orders/serializers.py', 'w').write(result)
print('Done' if result != f else 'ERROR')
