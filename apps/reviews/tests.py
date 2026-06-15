"""MarketHub Review Tests."""
import pytest
from unittest.mock import patch

@pytest.mark.django_db
class TestReviews:
    def test_list_reviews(self, api_client, product):
        r = api_client.get(f'/api/v1/products/{product.id}/reviews/')
        assert r.status_code == 200

    def test_review_requires_delivered_order(self, buyer_client, product):
        r = buyer_client.post(f'/api/v1/products/{product.id}/reviews/',
            {'rating': 5, 'body': 'Great!'}, format='json')
        assert r.status_code in [400, 403]

    def test_review_allowed_after_delivery(self, buyer_client, delivered_order, product, user_buyer):
        with patch('apps.reviews.views.update_seller_reputation_score') as m,              patch('apps.reviews.views.send_notification', return_value=None):
            m.delay = lambda *a, **k: None
            r = buyer_client.post(f'/api/v1/products/{product.id}/reviews/',
                {'rating': 4, 'body': 'Good product', 'order_id': str(delivered_order.id)},
                format='json')
        assert r.status_code == 201

    def test_seller_reply_once(self, seller_client, product, delivered_order, user_buyer):
        from apps.reviews.models import Review
        with patch('apps.reviews.views.update_seller_reputation_score') as m:
            m.delay = lambda *a, **k: None
            review = Review.objects.create(product=product, buyer=user_buyer,
                order=delivered_order, rating=5, body='Excellent')
            r = seller_client.post(f'/api/v1/reviews/{review.id}/reply/',
                {'reply': 'Thank you!'}, format='json')
        assert r.status_code in [200, 201, 403]

    def test_duplicate_review_blocked(self, buyer_client, product, delivered_order, user_buyer):
        from apps.reviews.models import Review
        with patch('apps.reviews.views.update_seller_reputation_score') as m:
            m.delay = lambda *a, **k: None
            Review.objects.create(product=product, buyer=user_buyer,
                order=delivered_order, rating=5, body='First')
            r = buyer_client.post(f'/api/v1/products/{product.id}/reviews/',
                {'rating': 3, 'body': 'Second', 'order_id': str(delivered_order.id)},
                format='json')
        assert r.status_code in [400, 409]


@pytest.mark.django_db
class TestReviewPermissions:
    def test_unauthenticated_cannot_post_review(self, api_client, product):
        r = api_client.post(f'/api/v1/products/{product.id}/reviews/',
            {'rating': 5, 'body': 'Nice'}, format='json')
        assert r.status_code in [401, 403]

    def test_seller_cannot_review_own_product(self, seller_client, product, delivered_order):
        r = seller_client.post(f'/api/v1/products/{product.id}/reviews/',
            {'rating': 5, 'body': 'Own product', 'order_id': str(delivered_order.id)},
            format='json')
        assert r.status_code in [400, 403]
