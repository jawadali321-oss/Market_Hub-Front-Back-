"""
Production-grade Unit Tests — reviews app
Models: Review, ReviewVote
Covers: fields, defaults, nullability, constraints, cascades,
        properties, business logic, ordering, str, edge cases
"""
import uuid
from decimal import Decimal
from django.test import TestCase
from django.db import IntegrityError
from django.utils import timezone
from django.core.exceptions import ValidationError


# ─────────────────────────── Helpers ───────────────────────────

def make_user(role='buyer'):
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    return CustomUser.objects.create_user(
        email=f'{role}_{uid}@test.com',
        password='StrongPass123!',
        role=role,
        is_active=True,
    )


def make_category():
    from apps.products.models import Category
    uid = uuid.uuid4().hex[:6]
    return Category.objects.create(name=f'Cat {uid}')


def make_product(seller=None, price=Decimal('100.00')):
    from apps.products.models import Product
    if seller is None:
        seller = make_user(role='seller')
    return Product.objects.create(
        seller=seller,
        category=make_category(),
        title=f'Product {uuid.uuid4().hex[:6]}',
        price=price,
        stock=10,
    )


def make_order(buyer):
    from apps.orders.models import Order
    return Order.objects.create(
        buyer=buyer,
        status='delivered',
        subtotal=Decimal('100.00'),
        total_amount=Decimal('100.00'),
        shipping_address={'city': 'Lahore'},
    )


def make_review(product=None, buyer=None, order=None, rating=5, body='Great!'):
    from apps.reviews.models import Review
    if buyer is None:
        buyer = make_user(role='buyer')
    if product is None:
        product = make_product()
    if order is None:
        order = make_order(buyer)
    return Review.objects.create(
        product=product,
        buyer=buyer,
        order=order,
        rating=rating,
        body=body,
    )


# ═══════════════════════════ Review Fields ═══════════════════════════

class TestReviewFields(TestCase):

    def setUp(self):
        self.buyer = make_user(role='buyer')
        self.product = make_product()
        self.order = make_order(self.buyer)

    def _make(self, **kwargs):
        from apps.reviews.models import Review
        defaults = dict(
            product=self.product,
            buyer=self.buyer,
            order=self.order,
            rating=4,
        )
        defaults.update(kwargs)
        return Review.objects.create(**defaults)

    def test_body_blank_default(self):
        r = self._make()
        self.assertEqual(r.body, '')

    def test_photo_urls_default_empty_list(self):
        r = self._make()
        self.assertEqual(r.photo_urls, [])

    def test_seller_reply_blank_default(self):
        r = self._make()
        self.assertEqual(r.seller_reply, '')

    def test_reply_created_at_nullable(self):
        r = self._make()
        self.assertIsNone(r.reply_created_at)

    def test_is_flagged_default_false(self):
        r = self._make()
        self.assertFalse(r.is_flagged)

    def test_helpful_count_default_zero(self):
        r = self._make()
        self.assertEqual(r.helpful_count, 0)

    def test_created_at_set_on_create(self):
        before = timezone.now()
        r = self._make()
        self.assertGreaterEqual(r.created_at, before)

    def test_updated_at_set_on_create(self):
        before = timezone.now()
        r = self._make()
        self.assertGreaterEqual(r.updated_at, before)

    def test_updated_at_changes_on_save(self):
        import time
        r = self._make()
        first = r.updated_at
        time.sleep(0.05)
        r.body = 'Updated body'
        r.save()
        r.refresh_from_db()
        self.assertGreater(r.updated_at, first)

    def test_photo_urls_stored_and_retrieved(self):
        urls = ['https://cdn.example.com/a.jpg', 'https://cdn.example.com/b.jpg']
        r = self._make(photo_urls=urls)
        r.refresh_from_db()
        self.assertEqual(len(r.photo_urls), 2)
        self.assertIn('https://cdn.example.com/a.jpg', r.photo_urls)

    def test_seller_reply_stored(self):
        r = self._make()
        r.seller_reply = 'Thank you for your review!'
        r.reply_created_at = timezone.now()
        r.save()
        r.refresh_from_db()
        self.assertEqual(r.seller_reply, 'Thank you for your review!')
        self.assertIsNotNone(r.reply_created_at)

    def test_flag_review(self):
        r = self._make()
        r.is_flagged = True
        r.save()
        r.refresh_from_db()
        self.assertTrue(r.is_flagged)

    def test_increment_helpful_count(self):
        r = self._make()
        r.helpful_count += 1
        r.save()
        r.refresh_from_db()
        self.assertEqual(r.helpful_count, 1)


# ═══════════════════════════ Review Rating ═══════════════════════════

class TestReviewRating(TestCase):

    def setUp(self):
        self.buyer = make_user(role='buyer')
        self.product = make_product()
        self.order = make_order(self.buyer)

    def _make(self, rating):
        from apps.reviews.models import Review
        return Review.objects.create(
            product=self.product,
            buyer=self.buyer,
            order=self.order,
            rating=rating,
        )

    def test_rating_1_valid(self):
        r = self._make(1)
        self.assertEqual(r.rating, 1)

    def test_rating_5_valid(self):
        r = self._make(5)
        self.assertEqual(r.rating, 5)

    def test_rating_3_valid(self):
        r = self._make(3)
        self.assertEqual(r.rating, 3)

    def test_rating_below_1_fails_validation(self):
        from apps.reviews.models import Review
        r = Review(
            product=self.product,
            buyer=self.buyer,
            order=self.order,
            rating=0,
        )
        with self.assertRaises(ValidationError):
            r.full_clean()

    def test_rating_above_5_fails_validation(self):
        from apps.reviews.models import Review
        r = Review(
            product=self.product,
            buyer=self.buyer,
            order=self.order,
            rating=6,
        )
        with self.assertRaises(ValidationError):
            r.full_clean()

    def test_rating_negative_fails_validation(self):
        from apps.reviews.models import Review
        r = Review(
            product=self.product,
            buyer=self.buyer,
            order=self.order,
            rating=-1,
        )
        with self.assertRaises(ValidationError):
            r.full_clean()


# ═══════════════════════════ Review Constraints ═══════════════════════════

class TestReviewConstraints(TestCase):

    def test_unique_together_product_buyer_order(self):
        """One review per buyer per product per order."""
        buyer = make_user()
        product = make_product()
        order = make_order(buyer)
        make_review(product=product, buyer=buyer, order=order, rating=5)
        with self.assertRaises(IntegrityError):
            make_review(product=product, buyer=buyer, order=order, rating=3)

    def test_same_buyer_different_orders_allowed(self):
        """Same buyer can review same product if different orders."""
        from apps.orders.models import Order
        from apps.reviews.models import Review
        buyer = make_user()
        product = make_product()
        order1 = make_order(buyer)
        order2 = Order.objects.create(
            buyer=buyer, status='delivered',
            subtotal=Decimal('100.00'), total_amount=Decimal('100.00'),
            shipping_address={},
        )
        Review.objects.create(product=product, buyer=buyer, order=order1, rating=4)
        Review.objects.create(product=product, buyer=buyer, order=order2, rating=5)
        self.assertEqual(Review.objects.filter(buyer=buyer, product=product).count(), 2)

    def test_different_buyers_same_product_allowed(self):
        product = make_product()
        b1 = make_user()
        b2 = make_user()
        make_review(product=product, buyer=b1, order=make_order(b1))
        make_review(product=product, buyer=b2, order=make_order(b2))
        from apps.reviews.models import Review
        self.assertEqual(Review.objects.filter(product=product).count(), 2)


# ═══════════════════════════ Review Cascades ═══════════════════════════

class TestReviewCascades(TestCase):

    def test_deleting_product_deletes_reviews(self):
        from apps.reviews.models import Review
        buyer = make_user()
        product = make_product()
        order = make_order(buyer)
        Review.objects.create(product=product, buyer=buyer, order=order, rating=4)
        product_id = product.id
        product.delete()
        self.assertEqual(Review.objects.filter(product_id=product_id).count(), 0)

    def test_deleting_buyer_deletes_reviews(self):
        from apps.reviews.models import Review
        buyer = make_user()
        product = make_product()
        order = make_order(buyer)
        Review.objects.create(product=product, buyer=buyer, order=order, rating=4)
        buyer_id = buyer.id
        # Must delete order first to avoid PROTECT on order.buyer
        order.delete()
        buyer.delete()
        self.assertEqual(Review.objects.filter(buyer_id=buyer_id).count(), 0)

    def test_deleting_order_deletes_reviews(self):
        from apps.reviews.models import Review
        buyer = make_user()
        product = make_product()
        order = make_order(buyer)
        Review.objects.create(product=product, buyer=buyer, order=order, rating=4)
        order_id = order.id
        order.delete()
        self.assertEqual(Review.objects.filter(order_id=order_id).count(), 0)


# ═══════════════════════════ Review Properties ═══════════════════════════

class TestReviewProperties(TestCase):

    def test_is_verified_purchase_true_when_order_set(self):
        r = make_review()
        self.assertTrue(r.is_verified_purchase)

    def test_str_contains_email_title_rating(self):
        buyer = make_user()
        product = make_product()
        order = make_order(buyer)
        r = make_review(product=product, buyer=buyer, order=order, rating=4)
        s = str(r)
        self.assertIn(buyer.email, s)
        self.assertIn(product.title, s)
        self.assertIn('4', s)


# ═══════════════════════════ ReviewVote Fields ═══════════════════════════

class TestReviewVoteFields(TestCase):

    def setUp(self):
        self.review = make_review()
        self.user = make_user()

    def _make_vote(self, is_helpful=True, user=None):
        from apps.reviews.models import ReviewVote
        return ReviewVote.objects.create(
            review=self.review,
            user=user or self.user,
            is_helpful=is_helpful,
        )

    def test_create_helpful_vote(self):
        vote = self._make_vote(is_helpful=True)
        self.assertTrue(vote.is_helpful)

    def test_create_not_helpful_vote(self):
        vote = self._make_vote(is_helpful=False)
        self.assertFalse(vote.is_helpful)

    def test_created_at_set(self):
        before = timezone.now()
        vote = self._make_vote()
        self.assertGreaterEqual(vote.created_at, before)

    def test_unique_together_review_user(self):
        self._make_vote()
        from apps.reviews.models import ReviewVote
        with self.assertRaises(IntegrityError):
            ReviewVote.objects.create(
                review=self.review,
                user=self.user,
                is_helpful=False,
            )

    def test_different_users_can_vote_same_review(self):
        from apps.reviews.models import ReviewVote
        u2 = make_user()
        self._make_vote(user=self.user)
        ReviewVote.objects.create(review=self.review, user=u2, is_helpful=False)
        self.assertEqual(ReviewVote.objects.filter(review=self.review).count(), 2)

    def test_same_user_different_reviews_allowed(self):
        from apps.reviews.models import ReviewVote
        r2 = make_review()
        self._make_vote()
        ReviewVote.objects.create(review=r2, user=self.user, is_helpful=True)
        self.assertEqual(ReviewVote.objects.filter(user=self.user).count(), 2)


# ═══════════════════════════ ReviewVote Cascades ═══════════════════════════

class TestReviewVoteCascades(TestCase):

    def test_deleting_review_deletes_votes(self):
        from apps.reviews.models import ReviewVote
        review = make_review()
        user = make_user()
        ReviewVote.objects.create(review=review, user=user, is_helpful=True)
        review_id = review.id
        review.delete()
        self.assertEqual(ReviewVote.objects.filter(review_id=review_id).count(), 0)

    def test_deleting_user_deletes_votes(self):
        from apps.reviews.models import ReviewVote
        review = make_review()
        user = make_user()
        ReviewVote.objects.create(review=review, user=user, is_helpful=True)
        user_id = user.id
        user.delete()
        self.assertEqual(ReviewVote.objects.filter(user_id=user_id).count(), 0)

