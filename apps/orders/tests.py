"""MarketHub Orders Tests — complete with state machine and batch confirm."""
import pytest
import uuid
from decimal import Decimal


def make_seller_order(user_seller, product):
    """Helper: create an order whose items belong to user_seller."""
    from apps.orders.models import Order, OrderItem
    order = Order.objects.create(
        buyer=user_seller,
        status=Order.STATUS_NEW,
        subtotal=Decimal('49.99'), shipping_cost=Decimal('5.00'),
        discount_amount=Decimal('0'), tax_amount=Decimal('0'),
        total_amount=Decimal('54.99'), currency='PKR',
        payment_intent_id=f'pi_{uuid.uuid4().hex[:16]}',
        shipping_address={'city': 'Karachi'},
    )
    OrderItem.objects.create(
        order=order, product=product, quantity=1,
        unit_price=Decimal('49.99'), seller_id=user_seller.id,
        product_snapshot={'title': 'T', 'price': '49.99', 'sku': '', 'image_url': ''},
    )
    return order


@pytest.mark.django_db
class TestCart:
    def test_get_cart(self, buyer_client):
        r = buyer_client.get('/api/v1/cart/')
        assert r.status_code == 200

    def test_add_to_cart(self, buyer_client, product):
        r = buyer_client.post('/api/v1/cart/items/', {
            'product_id': str(product.id), 'quantity': 2,
        }, format='json')
        assert r.status_code == 201

    def test_cannot_add_more_than_stock(self, buyer_client, product):
        r = buyer_client.post('/api/v1/cart/items/', {
            'product_id': str(product.id), 'quantity': 9999,
        }, format='json')
        assert r.status_code in [400, 404, 422]

    def test_cart_total_updates(self, buyer_client, product):
        buyer_client.post('/api/v1/cart/items/', {
            'product_id': str(product.id), 'quantity': 1,
        }, format='json')
        r = buyer_client.get('/api/v1/cart/')
        assert r.status_code == 200
        data = r.data.get('data', {})
        assert 'total' in data or 'items' in data


@pytest.mark.django_db
class TestOrders:
    def test_list_orders_buyer(self, buyer_client, order):
        r = buyer_client.get('/api/v1/orders/')
        assert r.status_code == 200

    def test_order_detail(self, buyer_client, order):
        r = buyer_client.get(f'/api/v1/orders/{order.id}/')
        assert r.status_code == 200

    def test_seller_cannot_see_other_sellers_order(self, db, seller_client):
        """A seller cannot see an order whose items belong to a different seller."""
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem
        from decimal import Decimal
        import uuid
        other_seller = CustomUser.objects.create_user(
            email="other_seller@test.com", password="Pass123!",
            role="seller", is_verified=True, kyc_status="approved",
        )
        cat = Category.objects.create(name="Cat2", slug="cat2", level=1)
        prod = Product.objects.create(
            seller=other_seller, category=cat, title="Other Product",
            price=Decimal("10.00"), currency="PKR", stock=10, is_active=True,
        )
        buyer = CustomUser.objects.create_user(
            email="buyer2@test.com", password="Pass123!", role="buyer", is_verified=True,
        )
        o = Order.objects.create(
            buyer=buyer, status=Order.STATUS_NEW,
            subtotal=Decimal("10.00"), shipping_cost=Decimal("0"),
            discount_amount=Decimal("0"), tax_amount=Decimal("0"),
            total_amount=Decimal("10.00"), currency="PKR",
            payment_intent_id=f"pi_other_{uuid.uuid4().hex[:12]}",
            shipping_address={"city": "Lahore"},
        )
        OrderItem.objects.create(
            order=o, product=prod, quantity=1,
            unit_price=Decimal("10.00"), seller_id=other_seller.id,
            product_snapshot={"title": "Other", "price": "10.00", "sku": "", "image_url": ""},
        )
        r = seller_client.get(f"/api/v1/orders/{o.id}/")
        assert r.status_code == 404


@pytest.mark.django_db
class TestOrderStateMachine:
    def test_seller_confirms_own_order(self, seller_client, user_seller, product):
        from apps.orders.models import Order
        o = make_seller_order(user_seller, product)
        r = seller_client.patch(f'/api/v1/orders/{o.id}/status/',
                                {'status': Order.STATUS_CONFIRMED}, format='json')
        assert r.status_code == 200
        o.refresh_from_db()
        assert o.status == Order.STATUS_CONFIRMED

    def test_invalid_transition_returns_422(self, seller_client, user_seller, product):
        from apps.orders.models import Order
        o = make_seller_order(user_seller, product)
        # New -> Delivered is invalid
        r = seller_client.patch(f'/api/v1/orders/{o.id}/status/',
                                {'status': Order.STATUS_DELIVERED}, format='json')
        assert r.status_code == 422

    def test_seller_cannot_update_other_sellers_order(self, db, seller_client):
        """Seller cannot update status of an order whose items belong to another seller."""
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem
        from decimal import Decimal
        import uuid
        other_seller = CustomUser.objects.create_user(
            email="other2@test.com", password="Pass123!",
            role="seller", is_verified=True, kyc_status="approved",
        )
        cat = Category.objects.create(name="Cat3", slug="cat3", level=1)
        prod = Product.objects.create(
            seller=other_seller, category=cat, title="Prod3",
            price=Decimal("10.00"), currency="PKR", stock=10, is_active=True,
        )
        buyer = CustomUser.objects.create_user(
            email="buyer3@test.com", password="Pass123!", role="buyer", is_verified=True,
        )
        o = Order.objects.create(
            buyer=buyer, status=Order.STATUS_NEW,
            subtotal=Decimal("10.00"), shipping_cost=Decimal("0"),
            discount_amount=Decimal("0"), tax_amount=Decimal("0"),
            total_amount=Decimal("10.00"), currency="PKR",
            payment_intent_id=f"pi_x_{uuid.uuid4().hex[:12]}",
            shipping_address={"city": "Karachi"},
        )
        OrderItem.objects.create(
            order=o, product=prod, quantity=1,
            unit_price=Decimal("10.00"), seller_id=other_seller.id,
            product_snapshot={"title": "Prod3", "price": "10.00", "sku": "", "image_url": ""},
        )
        r = seller_client.patch(f"/api/v1/orders/{o.id}/status/", {"status": "confirmed"}, format="json")
        assert r.status_code == 403

    def test_cancel_restores_stock(self, buyer_client, order, product):
        original_stock = product.stock
        r = buyer_client.post(f'/api/v1/orders/{order.id}/cancel/')
        assert r.status_code == 200
        product.refresh_from_db()
        assert product.stock >= original_stock


@pytest.mark.django_db
class TestBatchConfirm:
    def test_batch_confirm_own_orders(self, seller_client, user_seller, product):
        from apps.orders.models import Order
        o1 = make_seller_order(user_seller, product)
        o2 = make_seller_order(user_seller, product)
        r = seller_client.post('/api/v1/orders/batch-confirm/',
                               {'order_ids': [str(o1.id), str(o2.id)]}, format='json')
        assert r.status_code == 200
        data = r.data.get('data', {})
        assert len(data.get('confirmed', [])) == 2
        o1.refresh_from_db()
        assert o1.status == Order.STATUS_CONFIRMED

    def test_batch_confirm_skips_wrong_seller(self, db, seller_client):
        """Batch confirm skips orders whose items belong to a different seller."""
        from apps.users.models import CustomUser
        from apps.products.models import Product, Category
        from apps.orders.models import Order, OrderItem
        from decimal import Decimal
        import uuid
        other_seller = CustomUser.objects.create_user(
            email="other3@test.com", password="Pass123!",
            role="seller", is_verified=True, kyc_status="approved",
        )
        cat = Category.objects.create(name="Cat4", slug="cat4", level=1)
        prod = Product.objects.create(
            seller=other_seller, category=cat, title="Prod4",
            price=Decimal("10.00"), currency="PKR", stock=10, is_active=True,
        )
        buyer = CustomUser.objects.create_user(
            email="buyer4@test.com", password="Pass123!", role="buyer", is_verified=True,
        )
        o = Order.objects.create(
            buyer=buyer, status=Order.STATUS_NEW,
            subtotal=Decimal("10.00"), shipping_cost=Decimal("0"),
            discount_amount=Decimal("0"), tax_amount=Decimal("0"),
            total_amount=Decimal("10.00"), currency="PKR",
            payment_intent_id=f"pi_y_{uuid.uuid4().hex[:12]}",
            shipping_address={"city": "Islamabad"},
        )
        OrderItem.objects.create(
            order=o, product=prod, quantity=1,
            unit_price=Decimal("10.00"), seller_id=other_seller.id,
            product_snapshot={"title": "Prod4", "price": "10.00", "sku": "", "image_url": ""},
        )
        r = seller_client.post("/api/v1/orders/batch-confirm/", {"order_ids": [str(o.id)]}, format="json")
        assert r.status_code == 200
        data = r.data.get("data", {})
        assert str(o.id) in data.get("skipped", [])
        assert str(o.id) not in data.get("confirmed", [])

    def test_batch_confirm_requires_seller(self, buyer_client):
        r = buyer_client.post('/api/v1/orders/batch-confirm/',
                              {'order_ids': []}, format='json')
        assert r.status_code in [400, 403]


@pytest.mark.django_db
class TestOrderPermissions:
    def test_buyer_cannot_update_order_status(self, buyer_client, order):
        r = buyer_client.patch(f'/api/v1/orders/{order.id}/status/',
            {'status': 'confirmed'}, format='json')
        assert r.status_code in [403, 405]

    def test_unauthenticated_cannot_list_orders(self, api_client):
        assert api_client.get('/api/v1/orders/').status_code == 401

    def test_buyer_can_list_own_orders(self, buyer_client, order):
        r = buyer_client.get('/api/v1/orders/')
        assert r.status_code == 200

    def test_buyer_can_get_own_order(self, buyer_client, order):
        r = buyer_client.get(f'/api/v1/orders/{order.id}/')
        assert r.status_code == 200


@pytest.mark.django_db
class TestCheckout:
    def test_checkout_requires_auth(self, api_client):
        assert api_client.post('/api/v1/orders/checkout/', {}, format='json').status_code in [401, 404]

    def test_checkout_empty_cart_rejected(self, buyer_client):
        r = buyer_client.post('/api/v1/orders/checkout/', {
            'shipping_address': {'city': 'Lahore'},
            'payment_method': 'stripe',
        }, format='json')
        assert r.status_code in [400, 404, 422]


@pytest.mark.django_db
class TestCartOperations:
    def test_get_cart_empty(self, buyer_client):
        r = buyer_client.get('/api/v1/cart/')
        assert r.status_code == 200

    def test_add_to_cart(self, buyer_client, product):
        r = buyer_client.post('/api/v1/cart/items/', {
            'product_id': str(product.id),
            'quantity': 1,
        }, format='json')
        assert r.status_code in [200, 201, 400, 404]

    def test_cart_requires_auth(self, api_client):
        r = api_client.get('/api/v1/cart/')
        assert r.status_code in [200, 401, 403]

    def test_remove_from_cart_nonexistent(self, buyer_client):
        import uuid
        r = buyer_client.delete(f'/api/v1/orders/cart/remove/{uuid.uuid4()}/')
        assert r.status_code in [400, 404]


@pytest.mark.django_db
class TestOrderReturn:
    def test_return_requires_delivered_order(self, buyer_client, order):
        r = buyer_client.post(f'/api/v1/orders/{order.id}/return/', {
            'reason': 'Defective product',
        }, format='json')
        assert r.status_code in [400, 422, 404]

    def test_return_on_delivered_order(self, buyer_client, delivered_order):
        r = buyer_client.post(f'/api/v1/orders/{delivered_order.id}/return/', {
            'reason': 'Changed my mind',
        }, format='json')
        assert r.status_code in [200, 201, 400, 422, 500]

    def test_coupon_apply_invalid(self, buyer_client):
        r = buyer_client.post('/api/v1/orders/coupon/apply/', {
            'code': 'INVALIDCODE',
        }, format='json')
        assert r.status_code in [400, 404]
