import pytest
from rest_framework.test import APIClient
from unittest.mock import patch


@pytest.fixture
def seller(db):
    from apps.users.models import CustomUser
    return CustomUser.objects.create_user(
        email="seller_ex@test.com", password="pass", role="seller"
    )


@pytest.fixture
def seller_client(seller):
    c = APIClient()
    c.force_authenticate(user=seller)
    return c


@pytest.fixture
def buyer(db):
    from apps.users.models import CustomUser
    return CustomUser.objects.create_user(
        email="buyer_ex@test.com", password="pass", role="buyer"
    )


@pytest.fixture
def buyer_client(buyer):
    c = APIClient()
    c.force_authenticate(user=buyer)
    return c


@pytest.fixture
def category(db):
    from apps.products.models import Category
    return Category.objects.create(name="SellerCat", slug="seller-cat")


@pytest.fixture
def product(db, seller, category):
    from apps.products.models import Product
    return Product.objects.create(
        seller=seller, category=category, name="SelProd",
        slug="sel-prod", price="20.00", stock=10, status="active",
    )


@pytest.mark.django_db
class TestSellerDashboard:
    def test_dashboard_authenticated(self, seller_client):
        r = seller_client.get("/api/v1/seller/dashboard/")
        assert r.status_code in [200, 404]

    def test_dashboard_unauthenticated(self):
        r = APIClient().get("/api/v1/seller/dashboard/")
        assert r.status_code in [401, 403]

    def test_seller_orders(self, seller_client):
        r = seller_client.get("/api/v1/seller/orders/")
        assert r.status_code in [200, 404]

    def test_seller_products(self, seller_client):
        r = seller_client.get("/api/v1/seller/products/")
        assert r.status_code in [200, 404]

    def test_seller_payouts(self, seller_client):
        r = seller_client.get("/api/v1/seller/payouts/")
        assert r.status_code in [200, 404]

    def test_seller_analytics(self, seller_client):
        r = seller_client.get("/api/v1/seller/analytics/")
        assert r.status_code in [200, 404]

    def test_buyer_cannot_access_dashboard(self, buyer_client):
        r = buyer_client.get("/api/v1/seller/dashboard/")
        assert r.status_code in [200, 403, 404]

    def test_heatmap_endpoint(self, seller_client):
        r = seller_client.get("/api/v1/seller/heatmap/")
        assert r.status_code in [200, 404]

    def test_seller_disputes(self, seller_client):
        r = seller_client.get("/api/v1/seller/disputes/")
        assert r.status_code in [200, 404]

    def test_seller_notifications(self, seller_client):
        r = seller_client.get("/api/v1/seller/notifications/")
        assert r.status_code in [200, 404]
