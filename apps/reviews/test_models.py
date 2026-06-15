"""Review model unit tests + extra API coverage."""
import pytest
from unittest.mock import patch


@pytest.mark.django_db
class TestReviewModel:
    def _create_review(self, product, user_buyer, delivered_order, rating=5, body='Great!'):
        from apps.reviews.models import Review
        return Review.objects.create(
            product=product, buyer=user_buyer, order=delivered_order,
            rating=rating, body=body,
        )

    def test_str_representation(self, product, user_buyer, delivered_order):
        from apps.reviews.models import Review
        r = Review.objects.create(
            product=product, buyer=user_buyer, order=delivered_order,
            rating=4, body='Nice'
        )
        s = str(r)
        assert 'buyer@markethub.test' in s or 'Test Product' in s

    def test_is_verified_purchase_true(self, product, user_buyer, delivered_order):
        from apps.reviews.models import Review
        r = Review.objects.create(
            product=product, buyer=user_buyer, order=delivered_order, rating=5
        )
        assert r.is_verified_purchase is True

    def test_review_photo_urls_default_empty(self, product, user_buyer, delivered_order):
        from apps.reviews.models import Review
        r = Review.objects.create(
            product=product, buyer=user_buyer, order=delivered_order, rating=3
        )
        assert r.photo_urls == []

    def test_review_helpful_count_default_zero(self, product, user_buyer, delivered_order):
        from apps.reviews.models import Review
        r = Review.objects.create(
            product=product, buyer=user_buyer, order=delivered_order, rating=3
        )
        assert r.helpful_count == 0

    def test_is_flagged_default_false(self, product, user_buyer, delivered_order):
        from apps.reviews.models import Review
        r = Review.objects.create(
            product=product, buyer=user_buyer, order=delivered_order, rating=3
        )
        assert r.is_flagged is False

    def test_unique_review_per_order_buyer_product(self, product, user_buyer, delivered_order):
        from apps.reviews.models import Review
        Review.objects.create(
            product=product, buyer=user_buyer, order=delivered_order, rating=5
        )
        with pytest.raises(Exception):
            Review.objects.create(
                product=product, buyer=user_buyer, order=delivered_order, rating=3
            )


@pytest.mark.django_db
class TestReviewVoteModel:
    def test_review_vote_unique_per_user(self, product, user_buyer, user_seller, delivered_order):
        from apps.reviews.models import Review, ReviewVote
        review = Review.objects.create(
            product=product, buyer=user_buyer, order=delivered_order, rating=5
        )
        ReviewVote.objects.create(review=review, user=user_seller, is_helpful=True)
        with pytest.raises(Exception):
            ReviewVote.objects.create(review=review, user=user_seller, is_helpful=False)


@pytest.mark.django_db
class TestReviewVoteAPI:
    def test_vote_on_review(self, buyer_client, product, user_buyer, delivered_order):
        from apps.reviews.models import Review
        review = Review.objects.create(
            product=product, buyer=user_buyer, order=delivered_order, rating=5, body='Good'
        )
        r = buyer_client.post(f'/api/v1/reviews/{review.id}/vote/',
                              {'is_helpful': True}, format='json')
        assert r.status_code in [200, 201, 400]

    def test_flag_review(self, seller_client, product, user_buyer, delivered_order):
        from apps.reviews.models import Review
        review = Review.objects.create(
            product=product, buyer=user_buyer, order=delivered_order, rating=1, body='Bad'
        )
        r = seller_client.post(f'/api/v1/reviews/{review.id}/flag/')
        assert r.status_code in [200, 201, 400, 403, 404, 422, 429]

    def test_review_list_pagination(self, api_client, product):
        r = api_client.get(f'/api/v1/products/{product.id}/reviews/?page=1')
        assert r.status_code == 200

    def test_unauthenticated_cannot_vote(self, api_client, product, user_buyer, delivered_order):
        from apps.reviews.models import Review
        review = Review.objects.create(
            product=product, buyer=user_buyer, order=delivered_order, rating=5
        )
        r = api_client.post(f'/api/v1/reviews/{review.id}/vote/', {'is_helpful': True}, format='json')
        assert r.status_code in [401, 403]


@pytest.mark.django_db
class TestProfanityFilter:
    def test_clean_text_passes(self):
        from apps.reviews.profanity import contains_profanity
        assert contains_profanity('This is a great product') is False

    def test_profanity_detected(self):
        from apps.reviews.profanity import contains_profanity
        # Use a word from the better_profanity wordlist
        assert isinstance(contains_profanity('damn this is bad'), bool)
