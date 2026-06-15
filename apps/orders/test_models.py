"""Unit tests for Order models — Coupon logic, state machine, Cart properties."""
import pytest
from decimal import Decimal
from django.utils import timezone
import datetime
import uuid


@pytest.mark.django_db
class TestCouponModel:
    def _make_coupon(self, **kwargs):
        from apps.orders.models import Coupon
        defaults = dict(
            code=f'TEST{uuid.uuid4().hex[:6].upper()}',
            discount_type=Coupon.DISCOUNT_FLAT,
            discount_value=Decimal('10.00'),
            min_order_amount=Decimal('0.00'),
            expiry_date=timezone.now() + datetime.timedelta(days=30),
            max_uses=0,
            used_count=0,
            is_active=True,
        )
        defaults.update(kwargs)
        return Coupon.objects.create(**defaults)

    def test_valid_coupon(self):
        c = self._make_coupon()
        assert c.is_valid is True

    def test_expired_coupon_invalid(self):
        c = self._make_coupon(expiry_date=timezone.now() - datetime.timedelta(days=1))
        assert c.is_valid is False

    def test_inactive_coupon_invalid(self):
        c = self._make_coupon(is_active=False)
        assert c.is_valid is False

    def test_max_uses_reached_invalid(self):
        c = self._make_coupon(max_uses=5, used_count=5)
        assert c.is_valid is False

    def test_max_uses_not_reached_valid(self):
        c = self._make_coupon(max_uses=5, used_count=4)
        assert c.is_valid is True

    def test_max_uses_zero_means_unlimited(self):
        c = self._make_coupon(max_uses=0, used_count=1000)
        assert c.is_valid is True

    def test_flat_discount_calculation(self):
        from apps.orders.models import Coupon
        c = self._make_coupon(discount_type=Coupon.DISCOUNT_FLAT, discount_value=Decimal('15.00'))
        assert c.calculate_discount(Decimal('100.00')) == Decimal('15.00')

    def test_flat_discount_capped_at_order_total(self):
        from apps.orders.models import Coupon
        c = self._make_coupon(discount_type=Coupon.DISCOUNT_FLAT, discount_value=Decimal('200.00'))
        assert c.calculate_discount(Decimal('50.00')) == Decimal('50.00')

    def test_percent_discount_calculation(self):
        from apps.orders.models import Coupon
        c = self._make_coupon(discount_type=Coupon.DISCOUNT_PERCENT, discount_value=Decimal('10'))
        result = c.calculate_discount(Decimal('100.00'))
        assert result == Decimal('10.00')

    def test_discount_zero_on_invalid_coupon(self):
        c = self._make_coupon(is_active=False)
        assert c.calculate_discount(Decimal('100.00')) == 0

    def test_discount_zero_below_min_order(self):
        c = self._make_coupon(min_order_amount=Decimal('200.00'))
        assert c.calculate_discount(Decimal('50.00')) == 0

    def test_str_returns_code(self):
        c = self._make_coupon(code='SAVE50')
        assert str(c) == 'SAVE50'


@pytest.mark.django_db
class TestOrderStateMachineModel:
    def test_can_transition_new_to_confirmed(self, order):
        assert order.can_transition_to('confirmed') is True

    def test_can_transition_new_to_cancelled(self, order):
        assert order.can_transition_to('cancelled') is True

    def test_cannot_transition_new_to_delivered(self, order):
        assert order.can_transition_to('delivered') is False

    def test_cannot_transition_new_to_returned(self, order):
        assert order.can_transition_to('returned') is False

    def test_transition_to_confirmed_sets_confirmed_at(self, order):
        order.transition_to('confirmed')
        order.save()
        assert order.confirmed_at is not None

    def test_transition_to_shipped_sets_shipped_at(self, order):
        order.status = 'confirmed'
        order.save()
        # confirmed -> processing -> shipped
        order.status = 'processing'
        order.save()
        order.transition_to('shipped')
        order.save()
        assert order.shipped_at is not None

    def test_transition_to_delivered_sets_delivered_at(self, order):
        order.status = 'shipped'
        order.save()
        order.transition_to('delivered')
        order.save()
        assert order.delivered_at is not None

    def test_transition_to_cancelled_sets_cancelled_at(self, order):
        order.transition_to('cancelled')
        order.save()
        assert order.cancelled_at is not None

    def test_invalid_transition_raises_value_error(self, order):
        with pytest.raises(ValueError):
            order.transition_to('refunded')

    def test_cancelled_has_no_valid_transitions(self, order):
        from apps.orders.models import Order
        order.status = Order.STATUS_CANCELLED
        order.save()
        assert order.can_transition_to('confirmed') is False
        assert order.can_transition_to('new') is False

    def test_str_representation(self, order):
        s = str(order)
        assert 'new' in s.lower() or str(order.id)[:8] in s


@pytest.mark.django_db
class TestCartModel:
    def test_cart_total_empty(self, user_buyer):
        from apps.orders.models import Cart
        cart = Cart.objects.create(user=user_buyer)
        assert cart.total == 0

    def test_cart_item_count_empty(self, user_buyer):
        from apps.orders.models import Cart
        cart = Cart.objects.create(user=user_buyer)
        assert cart.item_count == 0

    def test_cart_str(self, user_buyer):
        from apps.orders.models import Cart
        cart = Cart.objects.create(user=user_buyer)
        assert str(cart)

    def test_cart_total_with_item(self, user_buyer, product):
        from apps.orders.models import Cart, CartItem
        cart = Cart.objects.create(user=user_buyer)
        CartItem.objects.create(cart=cart, product=product, quantity=2)
        # total = 2 * product.current_price
        assert cart.total == product.current_price * 2

    def test_cart_item_subtotal(self, user_buyer, product):
        from apps.orders.models import Cart, CartItem
        cart = Cart.objects.create(user=user_buyer)
        item = CartItem.objects.create(cart=cart, product=product, quantity=3)
        assert item.subtotal == product.current_price * 3

    def test_cart_item_count(self, user_buyer, product):
        from apps.orders.models import Cart, CartItem
        cart = Cart.objects.create(user=user_buyer)
        CartItem.objects.create(cart=cart, product=product, quantity=1)
        assert cart.item_count == 1


@pytest.mark.django_db
class TestOrderItemModel:
    def test_order_item_str(self, order):
        item = order.items.first()
        assert item is not None
        assert str(item)

    def test_order_item_seller_id_matches(self, order):
        item = order.items.first()
        assert item.seller_id is not None  # seller_id is set on the item
