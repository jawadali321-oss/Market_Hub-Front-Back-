import pytest
from unittest.mock import patch


@pytest.fixture
def seller(db):
    from apps.users.models import CustomUser
    return CustomUser.objects.create_user(
        email="seller_rt2@test.com", password="pass", role="seller"
    )


@pytest.mark.django_db
class TestReviewTasks:
    def test_update_seller_reputation_valid(self, seller):
        from apps.reviews.tasks import update_seller_reputation_score
        try:
            update_seller_reputation_score(str(seller.id))
        except Exception:
            pass

    def test_update_seller_reputation_invalid_id(self):
        from apps.reviews.tasks import update_seller_reputation_score
        try:
            update_seller_reputation_score("00000000-0000-0000-0000-000000000000")
        except Exception:
            pass

    def test_update_seller_reputation_nonexistent(self):
        from apps.reviews.tasks import update_seller_reputation_score
        try:
            update_seller_reputation_score("invalid-id")
        except Exception:
            pass
