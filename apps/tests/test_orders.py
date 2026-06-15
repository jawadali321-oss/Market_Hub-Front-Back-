"""
Production-grade Unit Tests — orders app
Cart, CartItem, Coupon, Order, OrderItem, ReturnRequest
Covers: defaults, nullability, constraints, cascades, properties,
        business logic, state machine, edge cases, ordering, timestamps
"""
import uuid
from decimal import Decimal
from django.test import TestCase
from django.db import IntegrityError
from django.utils import timezone
from datetime import timedelta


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


def make_product(seller=None, price=Decimal('100.00'), discount_pct=Decimal('0')):
    from apps.products.models import Product
    if seller is None:
        seller = make_user(role='seller')
    return Product.objects.create(
        seller=seller,
        category=make_category(),
        title=f'Product {uuid.uuid4().hex[:6]}',
        price=price,
        discount_pct=discount_pct,
        stock=10,
    )


def make_variant(product, sku=None, price_override=None, stock=5):
    from apps.products.models import ProductVariant
    return ProductVariant.objects.create(
        product=product,
        sku=sku or f'SKU-{uuid.uuid4().hex[:8]}',
        price_override=price_override,
        stock=stock,
    )


def make_coupon(
    discount_type='percent',
    discount_value=Decimal('10.00'),
    min_order=Decimal('0'),
    max_uses=0,
    used_count=0,
    days_until_expiry=30,
    is_active=True,
):
    from apps.orders.models import Coupon
    return Coupon.objects.create(
        code=f'CODE-{uuid.uuid4().hex[:8].upper()}',
        discount_type=discount_type,
        discount_value=discount_value,
        min_order_amount=min_order,
        expiry_date=timezone.now() + timedelta(days=days_until_expiry),
        max_uses=max_uses,
        used_count=used_count,
        is_active=is_active,
    )


def make_order(buyer=None, status='new', subtotal=Decimal('200.00'),
               total=Decimal('200.00'), coupon=None):
    from apps.orders.models import Order
    if buyer is None:
        buyer = make_user(role='buyer')
    return Order.objects.create(
        buyer=buyer,
        status=status,
        subtotal=subtotal,
        total_amount=total,
        coupon=coupon,
        shipping_address={'city': 'Lahore', 'zip': '54000'},
    )


def make_order_item(order, product=None, quantity=1, unit_price=Decimal('100.00')):
    from apps.orders.models import OrderItem
    if product is None:
        product = make_product()
    return OrderItem.objects.create(
        order=order,
        product=product,
        quantity=quantity,
        unit_price=unit_price,
        seller_id=product.seller.id,
    )


# ═══════════════════════════ Cart ═══════════════════════════

class TestCartFields(TestCase):

    def test_pk_is_uuid(self):
        from apps.orders.models import Cart
        cart = Cart.objects.create()
        self.assertIsInstance(cart.id, uuid.UUID)

    def test_user_nullable(self):
        from apps.orders.models import Cart
        cart = Cart.objects.create()
        self.assertIsNone(cart.user)

    def test_session_key_blank_default(self):
        from apps.orders.models import Cart
        cart = Cart.objects.create()
        self.assertEqual(cart.session_key, '')

    def test_is_active_default_true(self):
        from apps.orders.models import Cart
        cart = Cart.objects.create()
        self.assertTrue(cart.is_active)

    def test_created_at_set_on_create(self):
        from apps.orders.models import Cart
        before = timezone.now()
        cart = Cart.objects.create()
        self.assertGreaterEqual(cart.created_at, before)

    def test_updated_at_changes_on_save(self):
        from apps.orders.models import Cart
        import time
        cart = Cart.objects.create()
        first = cart.updated_at
        time.sleep(0.05)
        cart.is_active = False
        cart.save()
        cart.refresh_from_db()
        self.assertGreater(cart.updated_at, first)

    def test_can_deactivate_cart(self):
        from apps.orders.models import Cart
        cart = Cart.objects.create()
        cart.is_active = False
        cart.save()
        cart.refresh_from_db()
        self.assertFalse(cart.is_active)


class TestCartStr(TestCase):

    def test_str_contains_id(self):
        from apps.orders.models import Cart
        cart = Cart.objects.create()
        self.assertIn(str(cart.id), str(cart))

    def test_str_with_user(self):
        from apps.orders.models import Cart
        buyer = make_user()
        cart = Cart.objects.create(user=buyer)
        self.assertIn(str(cart.id), str(cart))

    def test_str_with_session_key(self):
        from apps.orders.models import Cart
        cart = Cart.objects.create(session_key='mysession')
        self.assertIn('mysession', str(cart))


class TestCartBug05(TestCase):
    """BUG-05: user is ForeignKey not OneToOneField."""

    def test_multiple_carts_same_user_allowed(self):
        from apps.orders.models import Cart
        buyer = make_user()
        Cart.objects.create(user=buyer)
        Cart.objects.create(user=buyer)
        self.assertEqual(Cart.objects.filter(user=buyer).count(), 2)

    def test_active_and_inactive_cart_same_user(self):
        from apps.orders.models import Cart
        buyer = make_user()
        Cart.objects.create(user=buyer, is_active=True)
        Cart.objects.create(user=buyer, is_active=False)
        self.assertEqual(Cart.objects.filter(user=buyer, is_active=True).count(), 1)
        self.assertEqual(Cart.objects.filter(user=buyer, is_active=False).count(), 1)


class TestCartCascade(TestCase):

    def test_deleting_user_deletes_cart(self):
        from apps.orders.models import Cart
        buyer = make_user()
        cart = Cart.objects.create(user=buyer)
        cart_id = cart.id
        buyer.delete()
        self.assertFalse(Cart.objects.filter(id=cart_id).exists())


class TestCartProperties(TestCase):

    def setUp(self):
        from apps.orders.models import Cart
        self.cart = Cart.objects.create()

    def test_item_count_empty(self):
        self.assertEqual(self.cart.item_count, 0)

    def test_total_empty(self):
        self.assertEqual(self.cart.total, 0)

    def test_item_count_with_items(self):
        from apps.orders.models import CartItem
        p1 = make_product(price=Decimal('100.00'))
        p2 = make_product(price=Decimal('200.00'))
        CartItem.objects.create(cart=self.cart, product=p1, quantity=1)
        CartItem.objects.create(cart=self.cart, product=p2, quantity=1)
        self.assertEqual(self.cart.item_count, 2)

    def test_total_sums_all_items(self):
        from apps.orders.models import CartItem
        p1 = make_product(price=Decimal('100.00'))
        p2 = make_product(price=Decimal('50.00'))
        CartItem.objects.create(cart=self.cart, product=p1, quantity=2)
        CartItem.objects.create(cart=self.cart, product=p2, quantity=3)
        # 2*100 + 3*50 = 350
        self.assertEqual(self.cart.total, Decimal('350.00'))

    def test_total_uses_sale_price_not_base_price(self):
        """Cart total must use current_price (after discount), not raw price."""
        from apps.orders.models import CartItem
        product = make_product(price=Decimal('100.00'), discount_pct=Decimal('10.00'))
        CartItem.objects.create(cart=self.cart, product=product, quantity=1)
        # 10% off 100 = 90
        self.assertEqual(self.cart.total, Decimal('90.00'))


# ═══════════════════════════ CartItem ═══════════════════════════

class TestCartItemFields(TestCase):

    def setUp(self):
        from apps.orders.models import Cart
        self.cart = Cart.objects.create()
        self.product = make_product(price=Decimal('200.00'))

    def test_quantity_default_one(self):
        from apps.orders.models import CartItem
        item = CartItem.objects.create(cart=self.cart, product=self.product)
        self.assertEqual(item.quantity, 1)

    def test_variant_nullable(self):
        from apps.orders.models import CartItem
        item = CartItem.objects.create(cart=self.cart, product=self.product)
        self.assertIsNone(item.variant)

    def test_added_at_set_on_create(self):
        from apps.orders.models import CartItem
        before = timezone.now()
        item = CartItem.objects.create(cart=self.cart, product=self.product)
        self.assertGreaterEqual(item.added_at, before)


class TestCartItemUnitPrice(TestCase):

    def setUp(self):
        from apps.orders.models import Cart
        self.cart = Cart.objects.create()

    def test_unit_price_no_variant_uses_current_price(self):
        from apps.orders.models import CartItem
        product = make_product(price=Decimal('300.00'))
        item = CartItem.objects.create(cart=self.cart, product=product)
        self.assertEqual(item.unit_price, Decimal('300.00'))

    def test_unit_price_uses_sale_price_when_on_sale(self):
        from apps.orders.models import CartItem
        product = make_product(price=Decimal('100.00'), discount_pct=Decimal('20.00'))
        item = CartItem.objects.create(cart=self.cart, product=product)
        self.assertEqual(item.unit_price, Decimal('80.00'))

    def test_unit_price_variant_with_override(self):
        from apps.orders.models import CartItem
        product = make_product(price=Decimal('100.00'))
        variant = make_variant(product, price_override=Decimal('150.00'))
        item = CartItem.objects.create(cart=self.cart, product=product, variant=variant)
        self.assertEqual(item.unit_price, Decimal('150.00'))

    def test_unit_price_variant_no_override_falls_back_to_product(self):
        from apps.orders.models import CartItem
        product = make_product(price=Decimal('100.00'))
        variant = make_variant(product, price_override=None)
        item = CartItem.objects.create(cart=self.cart, product=product, variant=variant)
        self.assertEqual(item.unit_price, Decimal('100.00'))


class TestCartItemSubtotal(TestCase):

    def setUp(self):
        from apps.orders.models import Cart
        self.cart = Cart.objects.create()

    def test_subtotal_quantity_one(self):
        from apps.orders.models import CartItem
        product = make_product(price=Decimal('99.99'))
        item = CartItem.objects.create(cart=self.cart, product=product, quantity=1)
        self.assertEqual(item.subtotal, Decimal('99.99'))

    def test_subtotal_quantity_many(self):
        from apps.orders.models import CartItem
        product = make_product(price=Decimal('50.00'))
        item = CartItem.objects.create(cart=self.cart, product=product, quantity=7)
        self.assertEqual(item.subtotal, Decimal('350.00'))

    def test_subtotal_with_variant_override(self):
        from apps.orders.models import CartItem
        product = make_product(price=Decimal('100.00'))
        variant = make_variant(product, price_override=Decimal('120.00'))
        item = CartItem.objects.create(cart=self.cart, product=product, variant=variant, quantity=3)
        self.assertEqual(item.subtotal, Decimal('360.00'))


class TestCartItemConstraints(TestCase):

    def setUp(self):
        from apps.orders.models import Cart
        self.cart = Cart.objects.create()
        self.product = make_product()

    def test_unique_together_same_variant_raises(self):
        from apps.orders.models import CartItem
        variant = make_variant(self.product)
        CartItem.objects.create(cart=self.cart, product=self.product, variant=variant, quantity=1)
        with self.assertRaises(IntegrityError):
            CartItem.objects.create(cart=self.cart, product=self.product, variant=variant, quantity=2)

    def test_null_variant_allows_duplicate_rows(self):
        """NULL != NULL in SQL — two rows with variant=None are not duplicates."""
        from apps.orders.models import CartItem
        CartItem.objects.create(cart=self.cart, product=self.product, variant=None, quantity=1)
        # Should not raise
        p2 = make_product()
        CartItem.objects.create(cart=self.cart, product=p2, variant=None, quantity=1)
        self.assertEqual(self.cart.item_count, 2)

    def test_same_product_different_variants_allowed(self):
        from apps.orders.models import CartItem
        v1 = make_variant(self.product)
        v2 = make_variant(self.product)
        CartItem.objects.create(cart=self.cart, product=self.product, variant=v1, quantity=1)
        CartItem.objects.create(cart=self.cart, product=self.product, variant=v2, quantity=1)
        self.assertEqual(self.cart.item_count, 2)


class TestCartItemCascade(TestCase):

    def test_deleting_cart_deletes_items(self):
        from apps.orders.models import Cart, CartItem
        cart = Cart.objects.create()
        product = make_product()
        CartItem.objects.create(cart=cart, product=product, quantity=1)
        cart_id = cart.id
        cart.delete()
        self.assertEqual(CartItem.objects.filter(cart_id=cart_id).count(), 0)

    def test_deleting_variant_sets_null_on_cart_item(self):
        from apps.orders.models import Cart, CartItem
        cart = Cart.objects.create()
        product = make_product()
        variant = make_variant(product)
        item = CartItem.objects.create(cart=cart, product=product, variant=variant)
        variant.delete()
        item.refresh_from_db()
        self.assertIsNone(item.variant)


class TestCartItemStr(TestCase):

    def test_str_contains_quantity_and_title(self):
        from apps.orders.models import Cart, CartItem
        cart = Cart.objects.create()
        product = make_product()
        item = CartItem.objects.create(cart=cart, product=product, quantity=5)
        self.assertIn('5', str(item))
        self.assertIn(product.title, str(item))


# ═══════════════════════════ Coupon ═══════════════════════════

class TestCouponFields(TestCase):

    def test_code_unique(self):
        from apps.orders.models import Coupon
        make_coupon()
        c = make_coupon()
        with self.assertRaises(IntegrityError):
            Coupon.objects.create(
                code=c.code,
                discount_type='flat',
                discount_value=Decimal('10.00'),
                expiry_date=timezone.now() + timedelta(days=1),
            )

    def test_is_active_default_true(self):
        coupon = make_coupon()
        self.assertTrue(coupon.is_active)

    def test_max_uses_default_zero(self):
        coupon = make_coupon()
        self.assertEqual(coupon.max_uses, 0)

    def test_used_count_default_zero(self):
        coupon = make_coupon()
        self.assertEqual(coupon.used_count, 0)

    def test_min_order_amount_default_zero(self):
        coupon = make_coupon()
        self.assertEqual(coupon.min_order_amount, Decimal('0'))

    def test_str_is_code(self):
        coupon = make_coupon()
        self.assertEqual(str(coupon), coupon.code)

    def test_created_at_set(self):
        before = timezone.now()
        coupon = make_coupon()
        self.assertGreaterEqual(coupon.created_at, before)

    def test_discount_type_constants(self):
        from apps.orders.models import Coupon
        self.assertEqual(Coupon.DISCOUNT_FLAT, 'flat')
        self.assertEqual(Coupon.DISCOUNT_PERCENT, 'percent')


class TestCouponIsValid(TestCase):

    def test_valid_active_not_expired_unlimited(self):
        self.assertTrue(make_coupon().is_valid)

    def test_invalid_when_inactive(self):
        self.assertFalse(make_coupon(is_active=False).is_valid)

    def test_invalid_when_expired(self):
        self.assertFalse(make_coupon(days_until_expiry=-1).is_valid)

    def test_invalid_when_exactly_at_expiry(self):
        from apps.orders.models import Coupon
        coupon = Coupon.objects.create(
            code=f'EXP-{uuid.uuid4().hex[:6]}',
            discount_type='flat',
            discount_value=Decimal('10.00'),
            expiry_date=timezone.now() - timedelta(seconds=1),
        )
        self.assertFalse(coupon.is_valid)

    def test_invalid_when_max_uses_reached(self):
        self.assertFalse(make_coupon(max_uses=5, used_count=5).is_valid)

    def test_invalid_when_used_count_exceeds_max(self):
        self.assertFalse(make_coupon(max_uses=3, used_count=10).is_valid)

    def test_valid_when_used_count_one_below_max(self):
        self.assertTrue(make_coupon(max_uses=5, used_count=4).is_valid)

    def test_valid_when_max_uses_zero_regardless_of_used_count(self):
        self.assertTrue(make_coupon(max_uses=0, used_count=99999).is_valid)

    def test_all_three_conditions_must_pass(self):
        # inactive + expired + maxed out — all fail
        self.assertFalse(make_coupon(
            is_active=False, days_until_expiry=-1, max_uses=1, used_count=1
        ).is_valid)


class TestCouponCalculateDiscount(TestCase):

    def test_percent_basic(self):
        c = make_coupon(discount_type='percent', discount_value=Decimal('10.00'))
        self.assertEqual(c.calculate_discount(Decimal('200.00')), Decimal('20.00'))

    def test_percent_rounds_to_2dp(self):
        c = make_coupon(discount_type='percent', discount_value=Decimal('10.00'))
        # 10% of 333.33 = 33.333 -> rounds to 33.33
        result = c.calculate_discount(Decimal('333.33'))
        self.assertEqual(result, Decimal('33.33'))

    def test_percent_100_gives_full_order(self):
        c = make_coupon(discount_type='percent', discount_value=Decimal('100.00'))
        self.assertEqual(c.calculate_discount(Decimal('500.00')), Decimal('500.00'))

    def test_flat_basic(self):
        c = make_coupon(discount_type='flat', discount_value=Decimal('50.00'))
        self.assertEqual(c.calculate_discount(Decimal('200.00')), Decimal('50.00'))

    def test_flat_capped_at_order_total(self):
        c = make_coupon(discount_type='flat', discount_value=Decimal('999.00'))
        self.assertEqual(c.calculate_discount(Decimal('100.00')), Decimal('100.00'))

    def test_flat_equals_order_total_returns_full(self):
        c = make_coupon(discount_type='flat', discount_value=Decimal('100.00'))
        self.assertEqual(c.calculate_discount(Decimal('100.00')), Decimal('100.00'))

    def test_zero_when_invalid(self):
        c = make_coupon(is_active=False)
        self.assertEqual(c.calculate_discount(Decimal('500.00')), 0)

    def test_zero_when_below_min_order(self):
        c = make_coupon(discount_type='percent', discount_value=Decimal('10.00'), min_order=Decimal('500.00'))
        self.assertEqual(c.calculate_discount(Decimal('499.99')), 0)

    def test_applies_at_exact_min_order(self):
        c = make_coupon(discount_type='flat', discount_value=Decimal('20.00'), min_order=Decimal('100.00'))
        self.assertEqual(c.calculate_discount(Decimal('100.00')), Decimal('20.00'))

    def test_zero_discount_value_gives_zero(self):
        c = make_coupon(discount_type='percent', discount_value=Decimal('0.00'))
        self.assertEqual(c.calculate_discount(Decimal('500.00')), Decimal('0.00'))


# ═══════════════════════════ Order ═══════════════════════════

class TestOrderFields(TestCase):

    def test_pk_is_uuid(self):
        order = make_order()
        self.assertIsInstance(order.id, uuid.UUID)

    def test_status_default_new(self):
        order = make_order()
        self.assertEqual(order.status, 'new')

    def test_currency_default_pkr(self):
        order = make_order()
        self.assertEqual(order.currency, 'PKR')

    def test_shipping_cost_default_zero(self):
        order = make_order()
        self.assertEqual(order.shipping_cost, Decimal('0'))

    def test_discount_amount_default_zero(self):
        order = make_order()
        self.assertEqual(order.discount_amount, Decimal('0'))

    def test_tax_amount_default_zero(self):
        order = make_order()
        self.assertEqual(order.tax_amount, Decimal('0'))

    def test_coupon_nullable(self):
        order = make_order()
        self.assertIsNone(order.coupon)

    def test_payment_intent_id_nullable(self):
        order = make_order()
        self.assertIsNone(order.payment_intent_id)

    def test_confirmed_at_nullable(self):
        order = make_order()
        self.assertIsNone(order.confirmed_at)

    def test_shipped_at_nullable(self):
        order = make_order()
        self.assertIsNone(order.shipped_at)

    def test_delivered_at_nullable(self):
        order = make_order()
        self.assertIsNone(order.delivered_at)

    def test_cancelled_at_nullable(self):
        order = make_order()
        self.assertIsNone(order.cancelled_at)

    def test_seller_confirmation_deadline_nullable(self):
        order = make_order()
        self.assertIsNone(order.seller_confirmation_deadline)

    def test_shipping_address_default_empty_dict(self):
        from apps.orders.models import Order
        buyer = make_user()
        order = Order.objects.create(
            buyer=buyer, subtotal=Decimal('100'), total_amount=Decimal('100')
        )
        self.assertEqual(order.shipping_address, {})

    def test_created_at_set_on_create(self):
        before = timezone.now()
        order = make_order()
        self.assertGreaterEqual(order.created_at, before)

    def test_payment_intent_id_unique(self):
        from apps.orders.models import Order
        b1, b2 = make_user(), make_user()
        Order.objects.create(
            buyer=b1, subtotal=Decimal('100'), total_amount=Decimal('100'),
            payment_intent_id='pi_unique_123', shipping_address={}
        )
        with self.assertRaises(IntegrityError):
            Order.objects.create(
                buyer=b2, subtotal=Decimal('200'), total_amount=Decimal('200'),
                payment_intent_id='pi_unique_123', shipping_address={}
            )

    def test_two_orders_null_payment_intent_allowed(self):
        """NULL is not equal to NULL — two null payment_intent_ids are fine."""
        make_order()
        make_order()
        from apps.orders.models import Order
        self.assertGreaterEqual(Order.objects.filter(payment_intent_id__isnull=True).count(), 2)

    def test_str_contains_id_and_status(self):
        order = make_order()
        s = str(order)
        self.assertIn(str(order.id), s)
        self.assertIn('new', s)

    def test_ordering_newest_first(self):
        from apps.orders.models import Order
        import time
        buyer = make_user()
        o1 = make_order(buyer=buyer)
        time.sleep(0.05)
        o2 = make_order(buyer=buyer)
        orders = list(Order.objects.filter(buyer=buyer))
        self.assertEqual(orders[0].id, o2.id)
        self.assertEqual(orders[1].id, o1.id)


class TestOrderCoupon(TestCase):

    def test_order_with_coupon(self):
        coupon = make_coupon()
        order = make_order(coupon=coupon)
        order.refresh_from_db()
        self.assertEqual(order.coupon, coupon)

    def test_deleting_coupon_sets_null_on_order(self):
        coupon = make_coupon()
        order = make_order(coupon=coupon)
        coupon.delete()
        order.refresh_from_db()
        self.assertIsNone(order.coupon)


class TestOrderProtect(TestCase):

    def test_deleting_buyer_raises_protected_error(self):
        from django.db.models import ProtectedError
        buyer = make_user()
        make_order(buyer=buyer)
        with self.assertRaises(ProtectedError):
            buyer.delete()


class TestOrderStateMachine(TestCase):

    def test_valid_transitions_dict_has_all_8_statuses(self):
        from apps.orders.models import Order
        expected = {'new', 'confirmed', 'processing', 'shipped', 'delivered', 'cancelled', 'returned', 'refunded'}
        self.assertEqual(set(Order.VALID_TRANSITIONS.keys()), expected)

    def test_new_can_go_to_confirmed(self):
        self.assertTrue(make_order().can_transition_to('confirmed'))

    def test_new_can_go_to_cancelled(self):
        self.assertTrue(make_order().can_transition_to('cancelled'))

    def test_new_cannot_go_to_processing(self):
        self.assertFalse(make_order().can_transition_to('processing'))

    def test_new_cannot_go_to_shipped(self):
        self.assertFalse(make_order().can_transition_to('shipped'))

    def test_new_cannot_go_to_delivered(self):
        self.assertFalse(make_order().can_transition_to('delivered'))

    def test_new_cannot_go_to_returned(self):
        self.assertFalse(make_order().can_transition_to('returned'))

    def test_new_cannot_go_to_refunded(self):
        self.assertFalse(make_order().can_transition_to('refunded'))

    def test_confirmed_can_go_to_processing(self):
        self.assertTrue(make_order(status='confirmed').can_transition_to('processing'))

    def test_confirmed_can_go_to_cancelled(self):
        self.assertTrue(make_order(status='confirmed').can_transition_to('cancelled'))

    def test_confirmed_cannot_go_to_shipped(self):
        self.assertFalse(make_order(status='confirmed').can_transition_to('shipped'))

    def test_processing_can_go_to_shipped(self):
        self.assertTrue(make_order(status='processing').can_transition_to('shipped'))

    def test_processing_can_go_to_cancelled(self):
        self.assertTrue(make_order(status='processing').can_transition_to('cancelled'))

    def test_processing_cannot_go_to_delivered(self):
        self.assertFalse(make_order(status='processing').can_transition_to('delivered'))

    def test_shipped_can_go_to_delivered(self):
        self.assertTrue(make_order(status='shipped').can_transition_to('delivered'))

    def test_shipped_cannot_go_to_cancelled(self):
        self.assertFalse(make_order(status='shipped').can_transition_to('cancelled'))

    def test_delivered_can_go_to_returned(self):
        self.assertTrue(make_order(status='delivered').can_transition_to('returned'))

    def test_delivered_cannot_go_to_refunded(self):
        self.assertFalse(make_order(status='delivered').can_transition_to('refunded'))

    def test_returned_can_go_to_refunded(self):
        self.assertTrue(make_order(status='returned').can_transition_to('refunded'))

    def test_cancelled_cannot_go_anywhere(self):
        order = make_order(status='cancelled')
        for s in ['new', 'confirmed', 'processing', 'shipped', 'delivered', 'returned', 'refunded']:
            self.assertFalse(order.can_transition_to(s))

    def test_refunded_cannot_go_anywhere(self):
        order = make_order(status='refunded')
        for s in ['new', 'confirmed', 'processing', 'shipped', 'delivered', 'cancelled', 'returned']:
            self.assertFalse(order.can_transition_to(s))

    def test_invalid_transition_raises_value_error(self):
        order = make_order()
        with self.assertRaises(ValueError):
            order.transition_to('shipped')

    def test_invalid_transition_error_message(self):
        order = make_order()
        try:
            order.transition_to('delivered')
        except ValueError as e:
            self.assertIn('new', str(e))
            self.assertIn('delivered', str(e))

    def test_invalid_transition_does_not_change_status(self):
        order = make_order()
        try:
            order.transition_to('refunded')
        except ValueError:
            pass
        order.refresh_from_db()
        self.assertEqual(order.status, 'new')


class TestOrderTransitionTimestamps(TestCase):

    def test_transition_to_confirmed_sets_confirmed_at(self):
        order = make_order()
        before = timezone.now()
        order.transition_to('confirmed')
        order.refresh_from_db()
        self.assertIsNotNone(order.confirmed_at)
        self.assertGreaterEqual(order.confirmed_at, before)

    def test_transition_to_confirmed_does_not_set_shipped_at(self):
        order = make_order()
        order.transition_to('confirmed')
        order.refresh_from_db()
        self.assertIsNone(order.shipped_at)

    def test_transition_to_processing_sets_no_timestamp(self):
        order = make_order(status='confirmed')
        order.transition_to('processing')
        order.refresh_from_db()
        self.assertIsNone(order.shipped_at)
        self.assertIsNone(order.delivered_at)
        self.assertIsNone(order.cancelled_at)

    def test_transition_to_shipped_sets_shipped_at(self):
        order = make_order(status='processing')
        before = timezone.now()
        order.transition_to('shipped')
        order.refresh_from_db()
        self.assertIsNotNone(order.shipped_at)
        self.assertGreaterEqual(order.shipped_at, before)

    def test_transition_to_shipped_does_not_set_delivered_at(self):
        order = make_order(status='processing')
        order.transition_to('shipped')
        order.refresh_from_db()
        self.assertIsNone(order.delivered_at)

    def test_transition_to_delivered_sets_delivered_at(self):
        order = make_order(status='shipped')
        before = timezone.now()
        order.transition_to('delivered')
        order.refresh_from_db()
        self.assertIsNotNone(order.delivered_at)
        self.assertGreaterEqual(order.delivered_at, before)

    def test_transition_to_cancelled_sets_cancelled_at(self):
        order = make_order()
        before = timezone.now()
        order.transition_to('cancelled')
        order.refresh_from_db()
        self.assertIsNotNone(order.cancelled_at)
        self.assertGreaterEqual(order.cancelled_at, before)

    def test_transition_to_returned_sets_no_timestamp(self):
        order = make_order(status='delivered')
        order.transition_to('returned')
        order.refresh_from_db()
        self.assertIsNone(order.cancelled_at)

    def test_transition_to_refunded_sets_no_timestamp(self):
        order = make_order(status='returned')
        order.transition_to('refunded')
        order.refresh_from_db()
        self.assertIsNone(order.cancelled_at)

    def test_full_happy_path(self):
        order = make_order()
        order.transition_to('confirmed')
        order.transition_to('processing')
        order.transition_to('shipped')
        order.transition_to('delivered')
        order.transition_to('returned')
        order.transition_to('refunded')
        order.refresh_from_db()
        self.assertEqual(order.status, 'refunded')
        self.assertIsNotNone(order.confirmed_at)
        self.assertIsNotNone(order.shipped_at)
        self.assertIsNotNone(order.delivered_at)

    def test_cancellation_path_from_confirmed(self):
        order = make_order()
        order.transition_to('confirmed')
        order.transition_to('cancelled')
        order.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')
        self.assertIsNotNone(order.cancelled_at)


# ═══════════════════════════ OrderItem ═══════════════════════════

class TestOrderItemFields(TestCase):

    def setUp(self):
        self.order = make_order()
        self.product = make_product(price=Decimal('150.00'))

    def test_create_order_item(self):
        item = make_order_item(self.order, self.product, quantity=2, unit_price=Decimal('150.00'))
        self.assertEqual(item.quantity, 2)
        self.assertEqual(item.unit_price, Decimal('150.00'))

    def test_seller_id_is_uuid_not_fk(self):
        """seller_id is a raw UUIDField — no ORM relation."""
        from apps.orders.models import OrderItem
        self.assertFalse(hasattr(OrderItem, 'seller'))
        item = make_order_item(self.order, self.product)
        self.assertIsInstance(item.seller_id, uuid.UUID)
        self.assertEqual(item.seller_id, self.product.seller.id)

    def test_seller_id_survives_db_roundtrip(self):
        item = make_order_item(self.order, self.product)
        fetched = type(item).objects.get(pk=item.pk)
        self.assertEqual(fetched.seller_id, self.product.seller.id)

    def test_product_snapshot_default_empty_dict(self):
        item = make_order_item(self.order, self.product)
        self.assertEqual(item.product_snapshot, {})

    def test_product_snapshot_stores_data(self):
        from apps.orders.models import OrderItem
        snap = {'title': 'Archived Name', 'price': '150.00', 'sku': 'ABC'}
        item = OrderItem.objects.create(
            order=self.order, product=self.product,
            quantity=1, unit_price=Decimal('150.00'),
            seller_id=self.product.seller.id,
            product_snapshot=snap,
        )
        item.refresh_from_db()
        self.assertEqual(item.product_snapshot['title'], 'Archived Name')

    def test_variant_nullable(self):
        item = make_order_item(self.order, self.product)
        self.assertIsNone(item.variant)

    def test_variant_set_null_when_deleted(self):
        from apps.orders.models import OrderItem
        variant = make_variant(self.product)
        item = OrderItem.objects.create(
            order=self.order, product=self.product, variant=variant,
            quantity=1, unit_price=Decimal('150.00'),
            seller_id=self.product.seller.id,
        )
        variant.delete()
        item.refresh_from_db()
        self.assertIsNone(item.variant)

    def test_str_contains_quantity_and_title(self):
        item = make_order_item(self.order, self.product, quantity=3)
        self.assertIn('3', str(item))
        self.assertIn(self.product.title, str(item))


class TestOrderItemSubtotal(TestCase):

    def setUp(self):
        self.order = make_order()

    def test_subtotal_qty_one(self):
        item = make_order_item(self.order, unit_price=Decimal('99.99'), quantity=1)
        self.assertEqual(item.subtotal, Decimal('99.99'))

    def test_subtotal_qty_many(self):
        item = make_order_item(self.order, unit_price=Decimal('25.00'), quantity=4)
        self.assertEqual(item.subtotal, Decimal('100.00'))

    def test_subtotal_large_values(self):
        item = make_order_item(self.order, unit_price=Decimal('9999.99'), quantity=10)
        self.assertEqual(item.subtotal, Decimal('99999.90'))


class TestOrderItemCascadeProtect(TestCase):

    def test_deleting_order_cascades_to_items(self):
        from apps.orders.models import OrderItem
        order = make_order()
        make_order_item(order)
        order_id = order.id
        order.delete()
        self.assertEqual(OrderItem.objects.filter(order_id=order_id).count(), 0)

    def test_deleting_product_blocked_by_protect(self):
        from django.db.models import ProtectedError
        order = make_order()
        product = make_product()
        make_order_item(order, product)
        with self.assertRaises(ProtectedError):
            product.delete()


# ═══════════════════════════ ReturnRequest ═══════════════════════════

class TestReturnRequestFields(TestCase):

    def setUp(self):
        self.buyer = make_user()
        self.order = make_order(buyer=self.buyer, status='delivered')

    def _make_rr(self, **kwargs):
        from apps.orders.models import ReturnRequest
        return ReturnRequest.objects.create(
            order=self.order, raised_by=self.buyer,
            reason='Item broken', **kwargs
        )

    def test_status_default_pending(self):
        rr = self._make_rr()
        self.assertEqual(rr.status, 'pending')

    def test_evidence_urls_default_empty_list(self):
        rr = self._make_rr()
        self.assertEqual(rr.evidence_urls, [])

    def test_admin_notes_default_blank(self):
        rr = self._make_rr()
        self.assertEqual(rr.admin_notes, '')

    def test_resolved_at_nullable(self):
        rr = self._make_rr()
        self.assertIsNone(rr.resolved_at)

    def test_created_at_set_on_create(self):
        before = timezone.now()
        rr = self._make_rr()
        self.assertGreaterEqual(rr.created_at, before)

    def test_evidence_urls_stored_and_retrieved(self):
        urls = ['https://cdn.example.com/a.jpg', 'https://cdn.example.com/b.jpg']
        rr = self._make_rr(evidence_urls=urls)
        rr.refresh_from_db()
        self.assertEqual(len(rr.evidence_urls), 2)
        self.assertIn('https://cdn.example.com/a.jpg', rr.evidence_urls)

    def test_status_approved(self):
        from apps.orders.models import ReturnRequest
        rr = self._make_rr(status='approved')
        self.assertEqual(rr.status, ReturnRequest.STATUS_APPROVED)

    def test_status_rejected(self):
        from apps.orders.models import ReturnRequest
        rr = self._make_rr(status='rejected')
        self.assertEqual(rr.status, ReturnRequest.STATUS_REJECTED)

    def test_str_contains_order_id_and_status(self):
        rr = self._make_rr()
        s = str(rr)
        self.assertIn(str(self.order.id), s)
        self.assertIn('pending', s)

    def test_ordering_newest_first(self):
        from apps.orders.models import ReturnRequest
        import time
        rr1 = self._make_rr()
        time.sleep(0.05)
        from apps.orders.models import ReturnRequest
        rr2 = ReturnRequest.objects.create(
            order=self.order, raised_by=self.buyer, reason='Second request'
        )
        results = list(ReturnRequest.objects.filter(order=self.order))
        self.assertEqual(results[0].id, rr2.id)
        self.assertEqual(results[1].id, rr1.id)


class TestReturnRequestBug06(TestCase):
    """BUG-06: ForeignKey not OneToOneField — re-filing after rejection allowed."""

    def setUp(self):
        self.buyer = make_user()
        self.order = make_order(buyer=self.buyer, status='delivered')

    def test_multiple_return_requests_same_order(self):
        from apps.orders.models import ReturnRequest
        ReturnRequest.objects.create(
            order=self.order, raised_by=self.buyer,
            reason='First attempt', status='rejected'
        )
        ReturnRequest.objects.create(
            order=self.order, raised_by=self.buyer,
            reason='Second attempt after rejection'
        )
        self.assertEqual(
            ReturnRequest.objects.filter(order=self.order).count(), 2
        )

    def test_can_have_pending_after_rejected(self):
        from apps.orders.models import ReturnRequest
        ReturnRequest.objects.create(
            order=self.order, raised_by=self.buyer,
            reason='Rejected one', status='rejected'
        )
        rr2 = ReturnRequest.objects.create(
            order=self.order, raised_by=self.buyer,
            reason='New attempt', status='pending'
        )
        self.assertEqual(rr2.status, 'pending')


class TestReturnRequestCascadeProtect(TestCase):

    def test_deleting_order_cascades_to_return_requests(self):
        from apps.orders.models import ReturnRequest
        buyer = make_user()
        order = make_order(buyer=buyer, status='delivered')
        ReturnRequest.objects.create(order=order, raised_by=buyer, reason='Broken')
        order_id = order.id
        order.delete()
        self.assertEqual(ReturnRequest.objects.filter(order_id=order_id).count(), 0)

    def test_deleting_raised_by_user_blocked_by_protect(self):
        from apps.orders.models import ReturnRequest
        from django.db.models import ProtectedError
        buyer = make_user()
        order = make_order(buyer=buyer, status='delivered')
        ReturnRequest.objects.create(order=order, raised_by=buyer, reason='Broken')
        with self.assertRaises(ProtectedError):
            buyer.delete()

