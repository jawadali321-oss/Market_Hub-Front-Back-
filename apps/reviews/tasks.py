"""
Celery tasks for reviews.
update_seller_reputation_score: recalculates seller's 0-100 score.
"""
import logging
from celery import shared_task
from django.db.models import Avg, Count, Q

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def update_seller_reputation_score(self, seller_id):
    """
    Reputation score (0-100):
      avg_rating/5 * 40  +  response_rate * 30  +  (1 - return_rate) * 30
    Saved to SellerProfile.reputation_score.
    """
    try:
        from apps.users.models import CustomUser, SellerProfile
        from apps.orders.models import Order, ReturnRequest
        from apps.reviews.models import Review
        from django.db.models import F

        seller = CustomUser.objects.get(id=seller_id)

        # Average rating from non-flagged reviews
        agg = Review.objects.filter(
            product__seller=seller, is_flagged=False
        ).aggregate(avg=Avg('rating'), total=Count('id'))
        avg_rating = float(agg['avg'] or 0)
        total_reviews = agg['total'] or 0

        # Response rate: % of reviews seller replied to
        if total_reviews > 0:
            replied = Review.objects.filter(
                product__seller=seller, is_flagged=False
            ).exclude(seller_reply='').count()
            response_rate = replied / total_reviews
        else:
            response_rate = 1.0

        # Return rate: % of delivered orders returned
        delivered_orders = Order.objects.filter(
            items__seller_id=seller_id, status=Order.STATUS_DELIVERED
        ).distinct().count()
        if delivered_orders > 0:
            returns = ReturnRequest.objects.filter(
                order__items__seller_id=seller_id, status=ReturnRequest.STATUS_APPROVED
            ).distinct().count()
            return_rate = min(returns / delivered_orders, 1.0)
        else:
            return_rate = 0.0

        score = (avg_rating / 5 * 40) + (response_rate * 30) + ((1 - return_rate) * 30)
        score = round(min(max(score, 0), 100), 2)

        # Save to SellerProfile
        profile, _ = SellerProfile.objects.get_or_create(user=seller)
        profile.reputation_score = score
        profile.save(update_fields=['reputation_score'])

        logger.info(f'Seller {seller_id} reputation score updated to {score}')
        return score

    except Exception as exc:
        logger.error(f'update_seller_reputation_score failed: {exc}')
        raise self.retry(exc=exc)
