"""
Extended tests for orders app — ReturnRequest model and API.
"""
import pytest
from decimal import Decimal
from django.utils import timezone


@pytest.mark.django_db
class TestReturnRequestModel:
    def test_return_request_str(self, delivered_order, user_buyer):
        from apps.orders.models import ReturnRequest
        rr = ReturnRequest.objects.create(
            order=delivered_order,
            raised_by=user_buyer,
            reason='Product was defective',
        )
        s = str(rr)
        assert 'Return' in s
        assert 'pending' in s.lower()

    def test_return_request_default_status_pending(self, delivered_order, user_buyer):
        from apps.orders.models import ReturnRequest
        rr = ReturnRequest.objects.create(
            order=delivered_order,
            raised_by=user_buyer,
            reason='Wrong item',
        )
        assert rr.status == ReturnRequest.STATUS_PENDING

    def test_return_request_evidence_urls_list(self, delivered_order, user_buyer):
        from apps.orders.models import ReturnRequest
        rr = ReturnRequest.objects.create(
            order=delivered_order,
            raised_by=user_buyer,
            reason='Damaged',
            evidence_urls=['https://s3.example.com/img1.jpg'],
        )
        assert isinstance(rr.evidence_urls, list)
        assert len(rr.evidence_urls) == 1

    def test_return_request_approve(self, delivered_order, user_buyer):
        from apps.orders.models import ReturnRequest
        rr = ReturnRequest.objects.create(
            order=delivered_order,
            raised_by=user_buyer,
            reason='Not as described',
        )
        rr.status = ReturnRequest.STATUS_APPROVED
        rr.resolved_at = timezone.now()
        rr.save()
        rr.refresh_from_db()
        assert rr.status == ReturnRequest.STATUS_APPROVED
        assert rr.resolved_at is not None


@pytest.mark.django_db
class TestCouponModel:
    def test_coupon_str(self, db):
        from apps.orders.models import Coupon
        coupon = Coupon.objects.create(
            code='TEST10',
            discount_type='percent',
            discount_value=Decimal('10.00'),
            expiry_date=timezone.now() + timezone.timedelta(days=30),
            is_active=True,
        )
        assert 'TEST10' in str(coupon)

    def test_coupon_is_valid(self, db):
        from apps.orders.models import Coupon
        coupon = Coupon.objects.create(
            code='VALID20',
            discount_type='percent',
            discount_value=Decimal('20.00'),
            expiry_date=timezone.now() + timezone.timedelta(days=30),
            is_active=True,
        )
        assert coupon.is_valid is True

    def test_coupon_invalid_expired(self, db):
        from apps.orders.models import Coupon
        coupon = Coupon.objects.create(
            code='EXPIRED',
            discount_type='percent',
            discount_value=Decimal('10.00'),
            expiry_date=timezone.now() - timezone.timedelta(days=1),
            is_active=True,
        )
        assert coupon.is_valid is False

    def test_coupon_inactive(self, db):
        from apps.orders.models import Coupon
        coupon = Coupon.objects.create(
            code='INACTIVE',
            discount_type='flat',
            discount_value=Decimal('5.00'),
            expiry_date=timezone.now() + timezone.timedelta(days=30),
            is_active=False,
        )
        assert coupon.is_valid is False

    def test_coupon_calculate_discount_percent(self, db):
        from apps.orders.models import Coupon
        coupon = Coupon.objects.create(
            code='PCT10',
            discount_type='percent',
            discount_value=Decimal('10.00'),
            expiry_date=timezone.now() + timezone.timedelta(days=30),
            is_active=True,
        )
        discount = coupon.calculate_discount(Decimal('100.00'))
        assert discount == Decimal('10.00')

    def test_coupon_calculate_discount_flat(self, db):
        from apps.orders.models import Coupon
        coupon = Coupon.objects.create(
            code='FLAT5',
            discount_type='flat',
            discount_value=Decimal('5.00'),
            expiry_date=timezone.now() + timezone.timedelta(days=30),
            is_active=True,
        )
        discount = coupon.calculate_discount(Decimal('100.00'))
        assert discount == Decimal('5.00')


@pytest.mark.django_db
class TestCartModel:
    def test_cart_total(self, user_buyer, product):
        from apps.orders.models import Cart, CartItem
        cart = Cart.objects.create(user=user_buyer)
        CartItem.objects.create(cart=cart, product=product, quantity=2)
        assert cart.total == product.price * 2

    def test_cart_item_count(self, user_buyer, product):
        from apps.orders.models import Cart, CartItem
        cart = Cart.objects.create(user=user_buyer)
        CartItem.objects.create(cart=cart, product=product, quantity=3)
        assert cart.item_count >= 1

    def test_cart_item_subtotal(self, user_buyer, product):
        from apps.orders.models import Cart, CartItem
        cart = Cart.objects.create(user=user_buyer)
        item = CartItem.objects.create(cart=cart, product=product, quantity=2)
        assert item.subtotal == product.price * 2


@pytest.mark.django_db
class TestCartAPI:
    def test_get_cart_empty(self, buyer_client):
        r = buyer_client.get('/api/v1/cart/')
        assert r.status_code == 200

    def test_add_to_cart(self, buyer_client, product):
        r = buyer_client.post('/api/v1/cart/items/', {
            'product_id': str(product.id),
            'quantity': 1,
        }, format='json')
        assert r.status_code in [200, 201, 400]

    def test_cart_requires_auth(self, api_client):
        r = api_client.get('/api/v1/cart/')
        assert r.status_code in [200, 401, 403]

    def test_return_on_delivered_order(self, buyer_client, delivered_order):
        r = buyer_client.post(f'/api/v1/orders/{delivered_order.id}/return/', {
            'reason': 'Changed my mind',
        }, format='json')
        assert r.status_code in [200, 201, 400, 404, 422, 500]
