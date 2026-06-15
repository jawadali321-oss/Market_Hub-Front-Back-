"""
Production-grade API Tests — reviews app
Covers: ProductReviewListCreateView, ReviewReplyView, ReviewVoteView, ReviewFlagView
"""
from django.core.cache import cache
import uuid
from decimal import Decimal
from unittest.mock import patch
from django.test import TestCase
from rest_framework.test import APIClient


def make_user(role='buyer'):
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    return CustomUser.objects.create_user(
        email=f'{role}_{uid}@test.com',
        password='StrongPass123!',
        role=role, is_active=True, is_verified=True,
    )


def auth_client(user):
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    refresh = RefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(refresh.access_token)}')
    return client


def make_product(seller=None):
    from apps.products.models import Product, Category
    if seller is None:
        seller = make_user(role='seller')
    uid = uuid.uuid4().hex[:6]
    cat = Category.objects.create(name=f'Cat{uid}')
    return Product.objects.create(
        seller=seller, category=cat,
        title=f'Product {uid}', description='',
        price=Decimal('100.00'), stock=10, is_active=True,
    )


def make_delivered_order(buyer, product):
    from apps.orders.models import Order, OrderItem
    order = Order.objects.create(
        buyer=buyer, status='delivered',
        subtotal=Decimal('100.00'), total_amount=Decimal('100.00'),
        shipping_cost=Decimal('0'), discount_amount=Decimal('0'),
        tax_amount=Decimal('0'), currency='USD', shipping_address={},
        payment_intent_id=f'pi_{uuid.uuid4().hex[:8]}',
    )
    OrderItem.objects.create(
        order=order, product=product,
        quantity=1, unit_price=Decimal('100.00'),
        seller_id=product.seller.id,
        product_snapshot={'title': product.title},
    )
    return order


# ═══════════════════════════ Review List ═══════════════════════════

class TestReviewList(TestCase):

    def test_list_reviews_public(self):
        product = make_product()
        client = APIClient()
        res = client.get(f'/api/v1/products/{product.id}/reviews/')
        self.assertEqual(res.status_code, 200)

    def test_list_reviews_nonexistent_product_returns_empty(self):
        client = APIClient()
        res = client.get(f'/api/v1/products/{uuid.uuid4()}/reviews/')
        self.assertEqual(res.status_code, 200)


# ═══════════════════════════ Review Create ═══════════════════════════

class TestReviewCreate(TestCase):

    @patch('apps.reviews.views.update_seller_reputation_score.delay')
    def test_buyer_can_review_delivered_order(self, mock_task):
        buyer = make_user(role='buyer')
        product = make_product()
        order = make_delivered_order(buyer, product)
        client = auth_client(buyer)
        res = client.post(f'/api/v1/products/{product.id}/reviews/', {
            'order_id': str(order.id),
            'rating': 5,
            'body': 'Excellent product!',
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data['success'])
        mock_task.assert_called_once()

    def test_cannot_review_without_delivered_order(self):
        from apps.orders.models import Order
        buyer = make_user(role='buyer')
        product = make_product()
        order = make_delivered_order(buyer, product)
        order.status = 'confirmed'
        order.save()
        client = auth_client(buyer)
        res = client.post(f'/api/v1/products/{product.id}/reviews/', {
            'order_id': str(order.id),
            'rating': 5,
        }, format='json')
        self.assertEqual(res.status_code, 403)

    @patch('apps.reviews.views.update_seller_reputation_score.delay')
    def test_duplicate_review_fails(self, mock_task):
        buyer = make_user(role='buyer')
        product = make_product()
        order = make_delivered_order(buyer, product)
        client = auth_client(buyer)
        client.post(f'/api/v1/products/{product.id}/reviews/', {
            'order_id': str(order.id),
            'rating': 5,
        }, format='json')
        res = client.post(f'/api/v1/products/{product.id}/reviews/', {
            'order_id': str(order.id),
            'rating': 3,
        }, format='json')
        self.assertEqual(res.status_code, 409)

    def test_unauthenticated_cannot_create_review(self):
        product = make_product()
        client = APIClient()
        res = client.post(f'/api/v1/products/{product.id}/reviews/', {
            'order_id': str(uuid.uuid4()),
            'rating': 5,
        }, format='json')
        self.assertEqual(res.status_code, 401)

    def test_rating_out_of_range_fails(self):
        buyer = make_user(role='buyer')
        product = make_product()
        order = make_delivered_order(buyer, product)
        client = auth_client(buyer)
        res = client.post(f'/api/v1/products/{product.id}/reviews/', {
            'order_id': str(order.id),
            'rating': 6,
        }, format='json')
        self.assertEqual(res.status_code, 400)


# ═══════════════════════════ Review Reply ═══════════════════════════

class TestReviewReply(TestCase):

    def _make_review(self):
        from apps.reviews.models import Review
        seller = make_user(role='seller')
        buyer = make_user(role='buyer')
        product = make_product(seller=seller)
        order = make_delivered_order(buyer, product)
        review = Review.objects.create(
            product=product, buyer=buyer, order=order, rating=4
        )
        return review, seller

    @patch('apps.reviews.views.update_seller_reputation_score.delay')
    def test_seller_can_reply_to_review(self, mock_task):
        review, seller = self._make_review()
        client = auth_client(seller)
        res = client.post(f'/api/v1/reviews/{review.id}/reply/', {
            'reply': 'Thank you for your feedback!'
        }, format='json')
        self.assertEqual(res.status_code, 200)
        review.refresh_from_db()
        self.assertEqual(review.seller_reply, 'Thank you for your feedback!')

    @patch('apps.reviews.views.update_seller_reputation_score.delay')
    def test_seller_cannot_reply_twice(self, mock_task):
        review, seller = self._make_review()
        client = auth_client(seller)
        client.post(f'/api/v1/reviews/{review.id}/reply/', {
            'reply': 'First reply'
        }, format='json')
        res = client.post(f'/api/v1/reviews/{review.id}/reply/', {
            'reply': 'Second reply'
        }, format='json')
        self.assertEqual(res.status_code, 403)

    def test_buyer_cannot_reply_to_review(self):
        review, _ = self._make_review()
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.post(f'/api/v1/reviews/{review.id}/reply/', {
            'reply': 'Hijacked reply'
        }, format='json')
        self.assertEqual(res.status_code, 403)

    def test_seller_cannot_reply_to_other_sellers_review(self):
        review, _ = self._make_review()
        other_seller = make_user(role='seller')
        client = auth_client(other_seller)
        res = client.post(f'/api/v1/reviews/{review.id}/reply/', {
            'reply': 'Wrong seller reply'
        }, format='json')
        self.assertEqual(res.status_code, 404)


# ═══════════════════════════ Review Vote ═══════════════════════════

class TestReviewVote(TestCase):

    def _make_review(self):
        from apps.reviews.models import Review
        buyer = make_user(role='buyer')
        product = make_product()
        order = make_delivered_order(buyer, product)
        return Review.objects.create(
            product=product, buyer=buyer, order=order, rating=4
        )

    def test_user_can_vote_helpful(self):
        review = self._make_review()
        voter = make_user(role='buyer')
        client = auth_client(voter)
        res = client.post(f'/api/v1/reviews/{review.id}/vote/', {
            'is_helpful': True
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertIn('helpful_count', res.data['data'])

    def test_user_can_change_vote(self):
        review = self._make_review()
        voter = make_user(role='buyer')
        client = auth_client(voter)
        client.post(f'/api/v1/reviews/{review.id}/vote/', {
            'is_helpful': True
        }, format='json')
        res = client.post(f'/api/v1/reviews/{review.id}/vote/', {
            'is_helpful': False
        }, format='json')
        self.assertEqual(res.status_code, 200)

    def test_unauthenticated_cannot_vote(self):
        review = self._make_review()
        client = APIClient()
        res = client.post(f'/api/v1/reviews/{review.id}/vote/', {
            'is_helpful': True
        }, format='json')
        self.assertEqual(res.status_code, 401)


# ═══════════════════════════ Review Flag ═══════════════════════════

class TestReviewFlag(TestCase):

    def _make_review(self):
        from apps.reviews.models import Review
        buyer = make_user(role='buyer')
        product = make_product()
        order = make_delivered_order(buyer, product)
        return Review.objects.create(
            product=product, buyer=buyer, order=order, rating=4
        )

    def test_buyer_can_flag_review(self):
        review = self._make_review()
        flagger = make_user(role='buyer')
        client = auth_client(flagger)
        res = client.post(f'/api/v1/reviews/{review.id}/flag/')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['data']['flagged'])

    def test_seller_cannot_flag_own_product_review(self):
        from apps.reviews.models import Review
        seller = make_user(role='seller')
        buyer = make_user(role='buyer')
        product = make_product(seller=seller)
        order = make_delivered_order(buyer, product)
        review = Review.objects.create(
            product=product, buyer=buyer, order=order, rating=1
        )
        client = auth_client(seller)
        res = client.post(f'/api/v1/reviews/{review.id}/flag/')
        self.assertEqual(res.status_code, 403)

    def test_unauthenticated_cannot_flag(self):
        review = self._make_review()
        client = APIClient()
        res = client.post(f'/api/v1/reviews/{review.id}/flag/')
        self.assertEqual(res.status_code, 401)

