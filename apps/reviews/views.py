"""MarketHub Review Views."""
import logging
import datetime
from django.core.cache import cache
from django.db import IntegrityError
from django.db.models import Avg, Count
from django.utils import timezone
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.orders.models import Order
from apps.products.models import Product
from .models import Review, ReviewVote, ReviewFlag, ProductReviewSummary
from .profanity import contains_profanity
from .serializers import (
    ReviewSerializer, ReviewCreateSerializer, ReviewEditSerializer,
    ReviewReplySerializer, ReviewVoteSerializer, ReviewFlagSerializer,
    ProductReviewSummarySerializer,
)
from .tasks import update_seller_reputation_score

logger = logging.getLogger(__name__)
REVIEW_WINDOW_DAYS = 30


class ReviewPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class ProductReviewListCreateView(APIView):
    """
    GET  /api/v1/products/<product_id>/reviews/
    POST /api/v1/products/<product_id>/reviews/
    """

    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticated()]

    def get(self, request, product_id):
        qs = Review.objects.filter(
            product_id=product_id, is_flagged=False
        ).select_related("buyer", "order")

        # --- filters ---
        star = request.query_params.get("star")
        if star and star.isdigit():
            qs = qs.filter(rating=int(star))

        media = request.query_params.get("media")
        if media == "photos":
            qs = qs.exclude(photo_urls=[])
        elif media == "videos":
            qs = qs.exclude(video_url="")

        verified = request.query_params.get("verified")
        if verified == "1":
            qs = qs.exclude(order=None)

        # --- sort ---
        sort = request.query_params.get("sort", "recent")
        if sort == "helpful":
            qs = qs.order_by("-helpful_count", "-created_at")
        elif sort == "highest":
            qs = qs.order_by("-rating", "-created_at")
        elif sort == "lowest":
            qs = qs.order_by("rating", "-created_at")
        else:
            qs = qs.order_by("-created_at")

        paginator = ReviewPagination()
        page = paginator.paginate_queryset(qs, request)
        serializer = ReviewSerializer(page, many=True)
        data = serializer.data

        # inject user vote if logged in
        if request.user.is_authenticated:
            my_votes = {
                v["review_id"]: v["is_helpful"]
                for v in ReviewVote.objects.filter(
                    review__in=[r["id"] for r in data], user=request.user
                ).values("review_id", "is_helpful")
            }
            for r in data:
                r["my_vote"] = my_votes.get(r["id"])

        return paginator.get_paginated_response({"success": True, "data": data})

    def post(self, request, product_id):
        serializer = ReviewCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        try:
            product = Product.objects.get(id=product_id, is_active=True)
        except Product.DoesNotExist:
            return Response({"success": False, "error": "Product not found"}, status=404)

        if product.seller_id == request.user.id:
            return Response({"success": False, "error": "Sellers cannot review their own products"}, status=403)

        try:
            order = Order.objects.get(
                id=d["order_id"], buyer=request.user,
                status=Order.STATUS_DELIVERED,
                items__product=product,
            )
        except Order.DoesNotExist:
            return Response({"success": False, "error": "No delivered order found for this product"}, status=403)

        # 30-day window check
        if order.updated_at and (timezone.now() - order.updated_at).days > REVIEW_WINDOW_DAYS:
            return Response({"success": False, "error": "Review window expired (30 days after delivery)"}, status=403)

        if Review.objects.filter(product=product, buyer=request.user, order=order).exists():
            return Response({"success": False, "error": "Already reviewed this order"}, status=409)

        body = d.get("body", "")
        is_flagged = contains_profanity(body)

        # sentiment score using TextBlob (free)
        sentiment = None
        try:
            from textblob import TextBlob
            if body:
                sentiment = round(TextBlob(body).sentiment.polarity, 3)
        except Exception:
            pass

        try:
            review = Review.objects.create(
                product=product, buyer=request.user, order=order,
                rating=d["rating"],
                quality_rating=d.get("quality_rating"),
                delivery_rating=d.get("delivery_rating"),
                seller_rating=d.get("seller_rating"),
                body=body,
                photo_urls=d.get("photo_urls", []),
                video_url=d.get("video_url", ""),
                tags=d.get("tags", []),
                is_flagged=is_flagged,
                sentiment_score=sentiment,
            )
        except IntegrityError:
            return Response({"success": False, "error": "Duplicate review"}, status=409)

        update_seller_reputation_score.delay(str(product.seller_id))
        _refresh_summary(product)

        return Response({"success": True, "data": ReviewSerializer(review).data}, status=201)


class ReviewDetailView(APIView):
    """
    PATCH  /api/v1/reviews/<review_id>/ — buyer edits own review (24hr)
    DELETE /api/v1/reviews/<review_id>/ — buyer deletes own review
    """
    permission_classes = [IsAuthenticated]

    def patch(self, request, review_id):
        try:
            review = Review.objects.get(id=review_id, buyer=request.user)
        except Review.DoesNotExist:
            return Response({"success": False, "error": "Review not found"}, status=404)

        if not review.can_edit:
            return Response({"success": False, "error": "Edit window expired (24 hours)"}, status=403)

        serializer = ReviewEditSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        for field in ["rating", "quality_rating", "delivery_rating", "seller_rating",
                      "body", "photo_urls", "video_url", "tags"]:
            if field in d:
                setattr(review, field, d[field])

        if "body" in d:
            review.is_flagged = contains_profanity(d["body"])
            try:
                from textblob import TextBlob
                review.sentiment_score = round(TextBlob(d["body"]).sentiment.polarity, 3)
            except Exception:
                pass

        review.save()
        _refresh_summary(review.product)
        return Response({"success": True, "data": ReviewSerializer(review).data})

    def delete(self, request, review_id):
        try:
            review = Review.objects.get(id=review_id, buyer=request.user)
        except Review.DoesNotExist:
            return Response({"success": False, "error": "Review not found"}, status=404)

        product = review.product
        review.delete()
        _refresh_summary(product)
        return Response({"success": True, "data": {"deleted": True}})


class ReviewReplyView(APIView):
    """POST /api/v1/reviews/<review_id>/reply/ — seller replies once"""
    permission_classes = [IsAuthenticated]

    def post(self, request, review_id):
        if request.user.role != "seller":
            return Response({"success": False, "error": "Sellers only"}, status=403)

        try:
            review = Review.objects.get(id=review_id, product__seller=request.user)
        except Review.DoesNotExist:
            return Response({"success": False, "error": "Review not found"}, status=404)

        if review.seller_reply:
            return Response({"success": False, "error": "Already replied"}, status=409)

        serializer = ReviewReplySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        review.seller_reply = serializer.validated_data["reply"]
        review.reply_created_at = timezone.now()
        review.save(update_fields=["seller_reply", "reply_created_at"])

        return Response({"success": True, "data": ReviewSerializer(review).data})


class ReviewVoteView(APIView):
    """POST /api/v1/reviews/<review_id>/vote/"""
    permission_classes = [IsAuthenticated]

    def post(self, request, review_id):
        try:
            review = Review.objects.get(id=review_id, is_flagged=False)
        except Review.DoesNotExist:
            return Response({"success": False, "error": "Review not found"}, status=404)

        if review.buyer_id == request.user.id:
            return Response({"success": False, "error": "Cannot vote on your own review"}, status=403)

        serializer = ReviewVoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ReviewVote.objects.update_or_create(
            review=review, user=request.user,
            defaults={"is_helpful": serializer.validated_data["is_helpful"]}
        )

        review.helpful_count = ReviewVote.objects.filter(review=review, is_helpful=True).count()
        review.not_helpful_count = ReviewVote.objects.filter(review=review, is_helpful=False).count()
        review.save(update_fields=["helpful_count", "not_helpful_count"])

        return Response({"success": True, "data": {
            "helpful_count": review.helpful_count,
            "not_helpful_count": review.not_helpful_count,
        }})


class ReviewFlagView(APIView):
    """POST /api/v1/reviews/<review_id>/flag/"""
    permission_classes = [IsAuthenticated]

    def post(self, request, review_id):
        user = request.user

        # rate limit: 10 flags per hour
        rate_key = f"review_flag:{user.id}"
        flag_count = cache.get(rate_key, 0)
        if flag_count >= 10:
            return Response({"success": False, "error": "Rate limit exceeded"}, status=429)
        try:
            cache.incr(rate_key)
        except ValueError:
            cache.set(rate_key, 1, timeout=3600)

        try:
            review = Review.objects.get(id=review_id)
        except Review.DoesNotExist:
            return Response({"success": False, "error": "Review not found"}, status=404)

        if review.buyer_id == user.id:
            return Response({"success": False, "error": "Cannot flag your own review"}, status=403)

        if Review.objects.filter(id=review_id, product__seller=user).exists() and user.role == "seller":
            return Response({"success": False, "error": "Sellers cannot flag reviews on own products"}, status=403)

        serializer = ReviewFlagSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        _, created = ReviewFlag.objects.get_or_create(
            review=review, reporter=user,
            defaults={"reason": serializer.validated_data["reason"]}
        )

        if created:
            review.flag_count = ReviewFlag.objects.filter(review=review).count()
            if review.flag_count >= 3:
                review.is_flagged = True
            review.save(update_fields=["flag_count", "is_flagged"])

        return Response({"success": True, "data": {"flagged": review.is_flagged, "flag_count": review.flag_count}})


class ProductReviewSummaryView(APIView):
    """GET /api/v1/products/<product_id>/review-summary/"""

    def get(self, request, product_id):
        try:
            summary = ProductReviewSummary.objects.get(product_id=product_id)
            return Response({"success": True, "data": ProductReviewSummarySerializer(summary).data})
        except ProductReviewSummary.DoesNotExist:
            # generate on the fly if not cached
            try:
                product = Product.objects.get(id=product_id)
            except Product.DoesNotExist:
                return Response({"success": False, "error": "Product not found"}, status=404)
            summary = _refresh_summary(product)
            if summary:
                return Response({"success": True, "data": ProductReviewSummarySerializer(summary).data})
            return Response({"success": True, "data": None})


def _refresh_summary(product):
    """Recalculate and store product review summary with TextBlob AI summary."""
    reviews = Review.objects.filter(product=product, is_flagged=False)
    total = reviews.count()
    if total == 0:
        ProductReviewSummary.objects.update_or_create(
            product=product,
            defaults={"ai_summary": "", "avg_rating": 0, "total_reviews": 0,
                      "star_breakdown": {}, "photo_count": 0, "video_count": 0}
        )
        return None

    agg = reviews.aggregate(
        avg=Avg("rating"),
        avg_q=Avg("quality_rating"),
        avg_d=Avg("delivery_rating"),
        avg_s=Avg("seller_rating"),
    )

    star_breakdown = {}
    for i in range(1, 6):
        star_breakdown[str(i)] = reviews.filter(rating=i).count()

    photo_count = sum(1 for r in reviews if r.photo_urls)
    video_count = reviews.exclude(video_url="").count()

    # TextBlob AI summary (free)
    ai_summary = ""
    try:
        from textblob import TextBlob
        bodies = list(reviews.exclude(body="").values_list("body", flat=True)[:50])
        if bodies:
            pos = [b for b in bodies if TextBlob(b).sentiment.polarity > 0.1]
            neg = [b for b in bodies if TextBlob(b).sentiment.polarity < -0.1]
            pos_words = " ".join(pos[:10])
            neg_words = " ".join(neg[:5])
            pos_summary = TextBlob(pos_words).noun_phrases[:3] if pos_words else []
            neg_summary = TextBlob(neg_words).noun_phrases[:2] if neg_words else []
            parts = []
            if pos_summary:
                parts.append(f"Buyers appreciate: {', '.join(pos_summary)}")
            if neg_summary:
                parts.append(f"Some concerns: {', '.join(neg_summary)}")
            ai_summary = ". ".join(parts) if parts else f"{total} reviews with {round(agg['avg'] or 0, 1)} avg rating"
    except Exception:
        ai_summary = f"{total} verified reviews"

    summary, _ = ProductReviewSummary.objects.update_or_create(
        product=product,
        defaults={
            "ai_summary": ai_summary,
            "avg_rating": round(agg["avg"] or 0, 2),
            "avg_quality": round(agg["avg_q"] or 0, 2),
            "avg_delivery": round(agg["avg_d"] or 0, 2),
            "avg_seller": round(agg["avg_s"] or 0, 2),
            "total_reviews": total,
            "star_breakdown": star_breakdown,
            "photo_count": photo_count,
            "video_count": video_count,
        }
    )
    return summary
