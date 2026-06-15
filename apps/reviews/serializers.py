"""Review serializers."""
from rest_framework import serializers
from .models import Review, ReviewVote, ReviewFlag, ProductReviewSummary


class ReviewSerializer(serializers.ModelSerializer):
    buyer_name = serializers.SerializerMethodField()
    is_verified_purchase = serializers.BooleanField(read_only=True)
    can_edit = serializers.BooleanField(read_only=True)

    class Meta:
        model = Review
        fields = [
            "id", "product", "buyer", "buyer_name", "order",
            "rating", "quality_rating", "delivery_rating", "seller_rating",
            "body", "photo_urls", "video_url", "tags",
            "seller_reply", "reply_created_at",
            "is_flagged", "helpful_count", "not_helpful_count",
            "sentiment_score", "is_verified_purchase", "can_edit",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "buyer", "seller_reply", "reply_created_at",
            "is_flagged", "helpful_count", "not_helpful_count",
            "sentiment_score", "created_at", "updated_at",
        ]

    def get_buyer_name(self, obj):
        return obj.masked_buyer_name


class ReviewCreateSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()
    rating = serializers.IntegerField(min_value=1, max_value=5)
    quality_rating = serializers.IntegerField(min_value=1, max_value=5, required=False)
    delivery_rating = serializers.IntegerField(min_value=1, max_value=5, required=False)
    seller_rating = serializers.IntegerField(min_value=1, max_value=5, required=False)
    body = serializers.CharField(max_length=1000, required=False, allow_blank=True, min_length=0)
    photo_urls = serializers.ListField(
        child=serializers.URLField(), max_length=5, required=False, default=list
    )
    video_url = serializers.URLField(required=False, allow_blank=True, default="")
    tags = serializers.ListField(
        child=serializers.CharField(max_length=50), max_length=5, required=False, default=list
    )


class ReviewEditSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5, required=False)
    quality_rating = serializers.IntegerField(min_value=1, max_value=5, required=False)
    delivery_rating = serializers.IntegerField(min_value=1, max_value=5, required=False)
    seller_rating = serializers.IntegerField(min_value=1, max_value=5, required=False)
    body = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    photo_urls = serializers.ListField(
        child=serializers.URLField(), max_length=5, required=False
    )
    video_url = serializers.URLField(required=False, allow_blank=True)
    tags = serializers.ListField(
        child=serializers.CharField(max_length=50), max_length=5, required=False
    )


class ReviewReplySerializer(serializers.Serializer):
    reply = serializers.CharField(max_length=1000)


class ReviewVoteSerializer(serializers.Serializer):
    is_helpful = serializers.BooleanField()


class ReviewFlagSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(
        choices=["spam", "fake", "offensive", "irrelevant", "other"],
        default="other"
    )


class ProductReviewSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductReviewSummary
        fields = [
            "ai_summary", "avg_rating", "avg_quality", "avg_delivery",
            "avg_seller", "total_reviews", "star_breakdown",
            "photo_count", "video_count", "generated_at",
        ]
