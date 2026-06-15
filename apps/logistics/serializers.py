"""MarketHub Logistics Serializers."""
from rest_framework import serializers
from .models import Shipment


class ShipmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shipment
        fields = ['id', 'order', 'courier', 'tracking_number', 'status',
                  'waybill_url', 'label_url', 'estimated_delivery',
                  'actual_delivery', 'created_at']
        read_only_fields = ['id', 'created_at']


class ShipmentCreateSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()
    courier = serializers.ChoiceField(choices=['tcs', 'leopards', 'fedex'])


class ShippingRateSerializer(serializers.Serializer):
    origin = serializers.DictField(child=serializers.CharField())
    destination = serializers.DictField(child=serializers.CharField())
    weight_kg = serializers.FloatField(min_value=0.1)
    length_cm = serializers.FloatField(min_value=1)
    width_cm = serializers.FloatField(min_value=1)
    height_cm = serializers.FloatField(min_value=1)
