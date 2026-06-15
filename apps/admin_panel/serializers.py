"""Admin panel serializers."""
from rest_framework import serializers
from apps.users.models import CustomUser
from .models import PromoBanner, Dispute


class UserManagementSerializer(serializers.ModelSerializer):
    class Meta:
        model  = CustomUser
        fields = ['id', 'email', 'display_name', 'role', 'is_active', 'is_verified', 'kyc_status', 'created_at']
        read_only_fields = ['id', 'email', 'created_at']


class KYCReviewSerializer(serializers.Serializer):
    decision         = serializers.ChoiceField(choices=['approve', 'reject'])
    rejection_reason = serializers.CharField(required=False, allow_blank=True)


class CommissionSerializer(serializers.Serializer):
    category_id    = serializers.IntegerField()
    rate           = serializers.DecimalField(max_digits=5, decimal_places=2)
    effective_date = serializers.DateField()


class DisputeSerializer(serializers.ModelSerializer):
    class Meta:
        model  = Dispute
        fields = ['id', 'order', 'raised_by', 'reason', 'evidence_urls',
                  'status', 'admin_notes', 'resolved_at', 'created_at']


class DisputeResolveSerializer(serializers.Serializer):
    decision      = serializers.ChoiceField(choices=['refund', 'close'])
    refund_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    admin_notes   = serializers.CharField(required=False, allow_blank=True)


class PromoBannerSerializer(serializers.ModelSerializer):
    class Meta:
        model  = PromoBanner
        fields = '__all__'
