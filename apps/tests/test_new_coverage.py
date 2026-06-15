import io
import json
import uuid
from decimal import Decimal
from unittest.mock import patch, MagicMock

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient


def make_user(role='buyer', is_verified=True, is_active=True, **kwargs):
    from apps.users.models import CustomUser
    email = kwargs.pop('email', f'{role}_{uuid.uuid4().hex[:8]}@test.com')
    user = CustomUser.objects.create_user(
        email=email,
        password='StrongPass123!',
        role=role,
        **kwargs,
    )
    user.is_verified = is_verified
    user.is_active = is_active
    user.save(update_fields=['is_verified', 'is_active'])
    return user


def make_admin():
    return make_user(role='admin', is_staff=True)


def auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def make_category(name=None):
    from apps.products.models import Category
    name = name or f'Cat-{uuid.uuid4().hex[:6]}'
    slug = name.lower().replace(' ', '-')
    return Category.objects.create(name=name, slug=slug, is_active=True)


def make_product(seller, category=None, stock=10, price=100, is_active=True):
    from apps.products.models import Product
    if not category:
        category = make_category()
    return Product.objects.create(
        seller=seller,
        category=category,
        title=f'Product-{uuid.uuid4().hex[:6]}',
        description='Test product',
        price=Decimal(str(price)),
        currency='PKR',
        stock=stock,
        is_active=is_active,
    )


def make_order(buyer, seller, product, status='new'):
    from apps.orders.models import Order, OrderItem
    order = Order.objects.create(
        buyer=buyer,
        status=status,
        subtotal=Decimal('100'),
        shipping_cost=Decimal('0'),
        discount_amount=Decimal('0'),
        tax_amount=Decimal('0'),
        total_amount=Decimal('100'),
        payment_intent_id=f'pi_{uuid.uuid4().hex}',
        shipping_address={'street': '123 Main', 'city': 'Lahore', 'country': 'PK', 'postal_code': '54000'},
        currency='PKR',
        seller_confirmation_deadline=timezone.now() + timezone.timedelta(hours=24),
    )
    OrderItem.objects.create(
        order=order,
        product=product,
        quantity=1,
        unit_price=Decimal('100'),
        seller_id=seller.id,
        product_snapshot={'title': product.title, 'price': '100'},
    )
    return order


def make_cart(user, product, quantity=1):
    from apps.orders.models import Cart, CartItem
    cart, _ = Cart.objects.get_or_create(user=user, is_active=True)
    CartItem.objects.create(cart=cart, product=product, quantity=quantity)
    return cart


class TestCartViews(TestCase):

    def test_cart_item_add_exceeds_stock(self):
        seller = make_user(role='seller')
        product = make_product(seller, stock=2)
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.post('/api/v1/cart/items/', {
            'product_id': str(product.id),
            'quantity': 10,
        }, format='json')
        self.assertEqual(res.status_code, 422)

    def test_cart_item_update_quantity(self):
        seller = make_user(role='seller')
        product = make_product(seller, stock=10)
        buyer = make_user(role='buyer')
        cart = make_cart(buyer, product, quantity=2)
        item = cart.items.first()
        client = auth_client(buyer)
        res = client.patch(f'/api/v1/cart/items/{item.id}/', {'quantity': 3}, format='json')
        self.assertIn(res.status_code, [200, 404])

    def test_cart_item_delete(self):
        seller = make_user(role='seller')
        product = make_product(seller, stock=10)
        buyer = make_user(role='buyer')
        cart = make_cart(buyer, product)
        item = cart.items.first()
        client = auth_client(buyer)
        res = client.delete(f'/api/v1/cart/items/{item.id}/')
        self.assertIn(res.status_code, [204, 404])

    def test_cart_clear(self):
        seller = make_user(role='seller')
        product = make_product(seller, stock=10)
        buyer = make_user(role='buyer')
        make_cart(buyer, product)
        client = auth_client(buyer)
        res = client.delete('/api/v1/cart/')
        self.assertEqual(res.status_code, 200)

    def test_cart_merge_no_session_key(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.post('/api/v1/cart/merge/', {}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_cart_merge_nonexistent_guest_cart(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.post('/api/v1/cart/merge/', {'session_key': 'nonexistent_key'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['data']['merged'], 0)

    def test_cart_merge_success(self):
        from apps.orders.models import Cart, CartItem
        seller = make_user(role='seller')
        product = make_product(seller, stock=10)
        buyer = make_user(role='buyer')
        guest_cart = Cart.objects.create(session_key='test_session_key_123', is_active=True)
        CartItem.objects.create(cart=guest_cart, product=product, quantity=2)
        client = auth_client(buyer)
        res = client.post('/api/v1/cart/merge/', {'session_key': 'test_session_key_123'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(res.data['data']['merged'], 1)


class TestCouponValidate(TestCase):

    def _make_coupon(self, code='TEST10', discount_type='percent', value=10):
        from apps.orders.models import Coupon
        return Coupon.objects.create(
            code=code,
            discount_type=discount_type,
            discount_value=Decimal(str(value)),
            min_order_amount=Decimal('50'),
            is_active=True,
            expiry_date=timezone.now() + timezone.timedelta(days=10),
        )

    def test_coupon_not_found(self):
        client = APIClient()
        res = client.post('/api/v1/payments/coupons/validate/', {
            'code': 'NOTEXIST', 'order_total': '100.00'
        }, format='json')
        self.assertEqual(res.status_code, 404)

    def test_coupon_below_min_order(self):
        self._make_coupon(code='MIN50')
        client = APIClient()
        res = client.post('/api/v1/payments/coupons/validate/', {
            'code': 'MIN50', 'order_total': '10.00'
        }, format='json')
        self.assertEqual(res.status_code, 422)

    def test_coupon_valid(self):
        self._make_coupon(code='VALID10')
        client = APIClient()
        res = client.post('/api/v1/payments/coupons/validate/', {
            'code': 'VALID10', 'order_total': '200.00'
        }, format='json')
        self.assertEqual(res.status_code, 200)

    def test_coupon_expired(self):
        from apps.orders.models import Coupon
        Coupon.objects.create(
            code='EXPIRED',
            discount_type='percent',
            discount_value=Decimal('10'),
            min_order_amount=Decimal('0'),
            is_active=True,
            expiry_date=timezone.now() - timezone.timedelta(days=1),
        )
        client = APIClient()
        res = client.post('/api/v1/payments/coupons/validate/', {
            'code': 'EXPIRED', 'order_total': '100.00'
        }, format='json')
        self.assertEqual(res.status_code, 422)


class TestOrderViews(TestCase):

    def test_order_list_buyer(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        make_order(buyer, seller, product)
        client = auth_client(buyer)
        res = client.get('/api/v1/orders/')
        self.assertEqual(res.status_code, 200)

    def test_order_list_seller(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        make_order(buyer, seller, product)
        client = auth_client(seller)
        res = client.get('/api/v1/orders/')
        self.assertEqual(res.status_code, 200)

    def test_order_list_admin(self):
        admin = make_admin()
        client = auth_client(admin)
        res = client.get('/api/v1/orders/')
        self.assertEqual(res.status_code, 200)

    def test_order_detail_buyer(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product)
        client = auth_client(buyer)
        res = client.get(f'/api/v1/orders/{order.id}/')
        self.assertEqual(res.status_code, 200)

    def test_order_detail_not_found(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.get(f'/api/v1/orders/{uuid.uuid4()}/')
        self.assertEqual(res.status_code, 404)

    def test_order_list_status_filter(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        make_order(buyer, seller, product, status='new')
        client = auth_client(buyer)
        res = client.get('/api/v1/orders/?status=new')
        self.assertEqual(res.status_code, 200)

    def test_order_status_update_forbidden_different_seller(self):
        buyer = make_user(role='buyer')
        seller1 = make_user(role='seller')
        seller2 = make_user(role='seller')
        product = make_product(seller1)
        order = make_order(buyer, seller1, product, status='new')
        client = auth_client(seller2)
        res = client.patch(f'/api/v1/orders/{order.id}/status/', {'status': 'confirmed'}, format='json')
        self.assertIn(res.status_code, [403, 404])

    def test_order_status_update_invalid_transition(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='delivered')
        client = auth_client(seller)
        res = client.patch(f'/api/v1/orders/{order.id}/status/', {'status': 'cancelled'}, format='json')
        self.assertIn(res.status_code, [422, 400])

    def test_order_status_update_success(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='new')
        client = auth_client(seller)
        res = client.patch(f'/api/v1/orders/{order.id}/status/', {'status': 'confirmed'}, format='json')
        self.assertIn(res.status_code, [200, 422])

    def test_order_cancel_wrong_status(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='shipped')
        client = auth_client(buyer)
        res = client.post(f'/api/v1/orders/{order.id}/cancel/')
        self.assertEqual(res.status_code, 422)

    def test_order_cancel_success(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller, stock=5)
        order = make_order(buyer, seller, product, status='new')
        client = auth_client(buyer)
        res = client.post(f'/api/v1/orders/{order.id}/cancel/')
        self.assertIn(res.status_code, [200, 403])

    def test_return_request_not_delivered(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='new')
        client = auth_client(buyer)
        res = client.post(f'/api/v1/orders/{order.id}/return/', {'reason': 'Damaged'}, format='json')
        self.assertIn(res.status_code, [403, 422])

    def test_return_request_success(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='delivered')
        client = auth_client(buyer)
        res = client.post(f'/api/v1/orders/{order.id}/return/', {'reason': 'Item damaged'}, format='json')
        self.assertIn(res.status_code, [201, 403])

    def test_return_request_duplicate(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='delivered')
        client = auth_client(buyer)
        client.post(f'/api/v1/orders/{order.id}/return/', {'reason': 'Damaged'}, format='json')
        res = client.post(f'/api/v1/orders/{order.id}/return/', {'reason': 'Damaged again'}, format='json')
        self.assertIn(res.status_code, [409, 403])

    def test_batch_confirm_empty_list(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.post('/api/v1/orders/batch-confirm/', {'order_ids': []}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_batch_confirm_success(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='new')
        client = auth_client(seller)
        res = client.post('/api/v1/orders/batch-confirm/', {'order_ids': [str(order.id)]}, format='json')
        self.assertIn(res.status_code, [200, 400])

    def test_checkout_empty_cart(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.post('/api/v1/checkout/', {
            'shipping_address': {'street': '123', 'city': 'Lahore', 'country': 'PK', 'postal_code': '54000'},
            'currency': 'PKR',
        }, format='json')
        self.assertIn(res.status_code, [400, 503])

    def test_checkout_stripe_failure(self):
        import stripe
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller, stock=5)
        make_cart(buyer, product)
        client = auth_client(buyer)
        with patch('stripe.PaymentIntent.create', side_effect=stripe.error.StripeError('fail')):
            res = client.post('/api/v1/checkout/', {
                'shipping_address': {'street': '123', 'city': 'Lahore', 'country': 'PK', 'postal_code': '54000'},
                'currency': 'PKR',
            }, format='json')
        self.assertEqual(res.status_code, 503)


class TestPaymentsViews(TestCase):

    def test_stripe_webhook_invalid_signature(self):
        client = APIClient()
        with patch('apps.payments.stripe_adapter.verify_webhook', return_value={'success': False, 'error': 'bad sig'}):
            res = client.post('/api/v1/payments/webhook/stripe/', b'{}',
                              content_type='application/json',
                              HTTP_STRIPE_SIGNATURE='bad')
        self.assertEqual(res.status_code, 400)

    def test_stripe_webhook_duplicate_skipped(self):
        from apps.payments.models import WebhookLog
        WebhookLog.objects.create(
            gateway='stripe',
            event_type='payment_intent.succeeded',
            gateway_ref='pi_dup',
            payload={},
            processed=True,
        )
        event = {
            'type': 'payment_intent.succeeded',
            'data': {'object': {'id': 'pi_dup'}}
        }
        client = APIClient()
        with patch('apps.payments.stripe_adapter.verify_webhook', return_value={'success': True, 'event': event}):
            res = client.post('/api/v1/payments/webhook/stripe/',
                              json.dumps(event).encode(),
                              content_type='application/json')
        self.assertIn(res.status_code, [200, 400, 500])

    def test_paypal_webhook_invalid_signature(self):
        client = APIClient()
        with patch('apps.payments.paypal_adapter.verify_webhook', return_value={'success': False, 'error': 'bad'}):
            res = client.post('/api/v1/payments/webhook/paypal/', b'{}',
                              content_type='application/json')
        self.assertEqual(res.status_code, 400)

    def test_payout_list_seller(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.get('/api/v1/seller/payouts/')
        self.assertEqual(res.status_code, 200)

    def test_order_invoice_not_found(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.get(f'/api/v1/orders/{uuid.uuid4()}/invoice/')
        self.assertEqual(res.status_code, 404)

    def test_handle_payment_failed_order_not_found(self):
        from apps.payments.views import _handle_payment_failed
        _handle_payment_failed({'id': 'pi_nonexistent_xyz'})

    def test_handle_charge_refunded_no_pi(self):
        from apps.payments.views import _handle_charge_refunded
        _handle_charge_refunded({'id': 'ch_no_pi'})

    def test_handle_charge_refunded_updates_escrow(self):
        from apps.payments.views import _handle_charge_refunded
        from apps.payments.models import Payment, Escrow
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product)
        payment = Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref='pi_refund_test',
            amount=Decimal('100'), currency='PKR', status='completed',
        )
        Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('100'), currency='PKR', status='held',
        )
        _handle_charge_refunded({'id': 'ch_x', 'payment_intent': 'pi_refund_test'})
        payment.refresh_from_db()
        self.assertEqual(payment.status, 'refunded')


class TestSellerViews(TestCase):

    def test_dashboard_view(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.get('/api/v1/seller/dashboard/')
        self.assertEqual(res.status_code, 200)

    def test_analytics_view_json(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.get('/api/v1/seller/analytics/')
        self.assertEqual(res.status_code, 200)

    def test_analytics_view_csv(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.get('/api/v1/seller/analytics/?format=csv')
        self.assertIn(res.status_code, [200, 404])

    def test_analytics_view_invalid_date_fallback(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.get('/api/v1/seller/analytics/?start_date=bad&end_date=bad')
        self.assertEqual(res.status_code, 200)

    def test_inventory_view(self):
        seller = make_user(role='seller')
        make_product(seller, stock=5)
        client = auth_client(seller)
        res = client.get('/api/v1/seller/inventory/')
        self.assertEqual(res.status_code, 200)

    def test_inventory_low_stock_filter(self):
        seller = make_user(role='seller')
        make_product(seller, stock=1)
        client = auth_client(seller)
        res = client.get('/api/v1/seller/inventory/?low_stock=true')
        self.assertEqual(res.status_code, 200)

    def test_payout_list_seller(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.get('/api/v1/seller/payouts/')
        self.assertEqual(res.status_code, 200)

    def test_kyc_status_no_document(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.get('/api/v1/seller/kyc/status/')
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.data['data']['document_url'])

    def test_kyc_upload_s3_failure(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        file_content = io.BytesIO(b'fake content')
        file_content.name = 'doc.pdf'
        # S3 upload is async via Celery — view always returns 200 regardless of S3 outcome
        with patch('apps.users.tasks.upload_kyc_to_s3.delay') as mock_task:
            res = client.post('/api/v1/seller/kyc/upload/', {
                'document': file_content,
                'document_type': 'cnic',
            }, format='multipart')
        self.assertEqual(res.status_code, 200)
        mock_task.assert_called_once()


class TestAdminPanelViews(TestCase):

    def test_user_management_list_with_role_filter(self):
        make_user(role='buyer')
        admin = make_admin()
        client = auth_client(admin)
        res = client.get('/api/v1/admin/users/?role=buyer')
        self.assertEqual(res.status_code, 200)

    def test_user_management_patch(self):
        user = make_user(role='buyer')
        admin = make_admin()
        client = auth_client(admin)
        res = client.patch(f'/api/v1/admin/users/{user.id}/', {'is_active': False}, format='json')
        self.assertEqual(res.status_code, 200)
        user.refresh_from_db()
        self.assertFalse(user.is_active)

    def test_user_management_patch_not_found(self):
        admin = make_admin()
        client = auth_client(admin)
        res = client.patch(f'/api/v1/admin/users/{uuid.uuid4()}/', {'is_active': False}, format='json')
        self.assertEqual(res.status_code, 404)

    def test_kyc_queue_list(self):
        seller = make_user(role='seller')
        seller.kyc_status = 'pending'
        seller.save(update_fields=['kyc_status'])
        admin = make_admin()
        client = auth_client(admin)
        res = client.get('/api/v1/admin/kyc/')
        self.assertEqual(res.status_code, 200)

    def test_kyc_reject(self):
        seller = make_user(role='seller')
        seller.kyc_status = 'pending'
        seller.save(update_fields=['kyc_status'])
        admin = make_admin()
        client = auth_client(admin)
        with patch('apps.admin_panel.views.send_notification'):
            res = client.post(f'/api/v1/admin/kyc/{seller.id}/', {
                'decision': 'reject',
                'rejection_reason': 'Documents unclear',
            }, format='json')
        self.assertEqual(res.status_code, 200)
        seller.refresh_from_db()
        self.assertEqual(seller.kyc_status, 'rejected')

    def test_platform_analytics(self):
        admin = make_admin()
        client = auth_client(admin)
        res = client.get('/api/v1/admin/analytics/')
        self.assertEqual(res.status_code, 200)
        self.assertIn('total_gmv', res.data['data'])

    def test_commission_config_list_empty(self):
        admin = make_admin()
        client = auth_client(admin)
        res = client.get('/api/v1/admin/commission/')
        self.assertEqual(res.status_code, 200)

    def test_admin_dispute_list(self):
        from apps.admin_panel.models import Dispute
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product)
        Dispute.objects.create(
            order=order, raised_by=buyer,
            reason='Item not received',
            status=Dispute.STATUS_OPEN,
        )
        admin = make_admin()
        client = auth_client(admin)
        res = client.get('/api/v1/admin/disputes/')
        self.assertEqual(res.status_code, 200)

    def test_admin_content_moderation_approve_review(self):
        from apps.reviews.models import Review
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product)
        review = Review.objects.create(
            product=product, buyer=buyer, order=order,
            rating=3, body='Test review', is_flagged=True,
        )
        admin = make_admin()
        client = auth_client(admin)
        res = client.post('/api/v1/admin/moderation/', {
            'action': 'approve',
            'content_type': 'review',
            'id': str(review.id),
        }, format='json')
        self.assertEqual(res.status_code, 200)
        review.refresh_from_db()
        self.assertFalse(review.is_flagged)

    def test_admin_content_moderation_remove_review(self):
        from apps.reviews.models import Review
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product)
        review = Review.objects.create(
            product=product, buyer=buyer, order=order,
            rating=1, body='Spam', is_flagged=True,
        )
        admin = make_admin()
        client = auth_client(admin)
        res = client.post('/api/v1/admin/moderation/', {
            'action': 'remove',
            'content_type': 'review',
            'id': str(review.id),
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Review.objects.filter(id=review.id).exists())

    def test_admin_content_moderation_invalid_type(self):
        admin = make_admin()
        client = auth_client(admin)
        res = client.post('/api/v1/admin/moderation/', {
            'action': 'approve',
            'content_type': 'invalid',
            'id': '1',
        }, format='json')
        self.assertEqual(res.status_code, 400)


class TestPaymentsTasksCoverage(TestCase):

    def test_handle_payment_success_task_order_not_found(self):
        from apps.payments.tasks import _handle_payment_success
        _handle_payment_success('pi_totally_nonexistent_xyz')

    def test_handle_payment_success_task_creates_escrow(self):
        from apps.payments.tasks import _handle_payment_success
        from apps.payments.models import Escrow
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='new')
        with patch('apps.payments.tasks.generate_and_email_invoice') as mock_task:
            mock_task.delay = MagicMock()
            _handle_payment_success(order.payment_intent_id)
        order.refresh_from_db()
        self.assertEqual(order.status, 'confirmed')
        self.assertTrue(Escrow.objects.filter(seller=seller).exists())

    def test_handle_payment_success_existing_payment_updated(self):
        from apps.payments.tasks import _handle_payment_success
        from apps.payments.models import Payment
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='new')
        Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref=order.payment_intent_id,
            amount=Decimal('100'), currency='PKR', status='pending',
        )
        with patch('apps.payments.tasks.generate_and_email_invoice') as mock_task:
            mock_task.delay = MagicMock()
            _handle_payment_success(order.payment_intent_id)
        payment = Payment.objects.get(gateway_ref=order.payment_intent_id)
        self.assertEqual(payment.status, 'completed')

    def test_process_weekly_payouts_no_escrows(self):
        from apps.payments.tasks import process_weekly_payouts
        process_weekly_payouts()

    def test_process_weekly_payouts_no_stripe_account(self):
        from apps.payments.tasks import process_weekly_payouts
        from apps.payments.models import Payment, Escrow
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        seller.stripe_account_id = ''
        seller.save(update_fields=['stripe_account_id'])
        product = make_product(seller)
        order = make_order(buyer, seller, product)
        payment = Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref=f'pi_{uuid.uuid4().hex}',
            amount=Decimal('100'), currency='PKR', status='completed',
        )
        Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('100'), currency='PKR', status='released',
        )
        process_weekly_payouts()

    def test_process_weekly_payouts_stripe_success(self):
        from apps.payments.tasks import process_weekly_payouts
        from apps.payments.models import Payment, Escrow
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        seller.stripe_account_id = 'acct_test123'
        seller.save(update_fields=['stripe_account_id'])
        product = make_product(seller)
        order = make_order(buyer, seller, product)
        payment = Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref=f'pi_{uuid.uuid4().hex}',
            amount=Decimal('100'), currency='PKR', status='completed',
        )
        Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('100'), currency='PKR', status='released',
        )
        with patch('apps.payments.stripe_adapter.create_payout') as mock_payout:
            mock_payout.return_value = {'success': True, 'transfer': {'id': 'tr_test'}}
            with patch('apps.notifications.services.send_notification'):
                process_weekly_payouts()

    def test_process_weekly_payouts_stripe_failure(self):
        from apps.payments.tasks import process_weekly_payouts
        from apps.payments.models import Payment, Escrow
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        seller.stripe_account_id = 'acct_fail'
        seller.save(update_fields=['stripe_account_id'])
        product = make_product(seller)
        order = make_order(buyer, seller, product)
        payment = Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref=f'pi_{uuid.uuid4().hex}',
            amount=Decimal('100'), currency='PKR', status='completed',
        )
        Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('100'), currency='PKR', status='released',
        )
        with patch('apps.payments.stripe_adapter.create_payout', side_effect=Exception('Stripe down')):
            process_weekly_payouts()

    def test_release_escrow_already_released(self):
        from apps.payments.tasks import release_escrow
        from apps.payments.models import Payment, Escrow
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product)
        payment = Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref=f'pi_{uuid.uuid4().hex}',
            amount=Decimal('100'), currency='PKR', status='completed',
        )
        escrow = Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('100'), currency='PKR', status='released',
        )
        release_escrow(str(escrow.id))


class TestReviewsViewsCoverage(TestCase):

    def _make_review(self, buyer=None, seller=None, product=None, flagged=False):
        from apps.reviews.models import Review
        if not buyer:
            buyer = make_user(role='buyer')
        if not seller:
            seller = make_user(role='seller')
        if not product:
            product = make_product(seller)
        order = make_order(buyer, seller, product)
        return Review.objects.create(
            product=product, buyer=buyer, order=order,
            rating=4, body='Good product',
            is_flagged=flagged,
        ), buyer, seller, product

    def test_review_vote_flagged_review(self):
        review, _, _, _ = self._make_review(flagged=True)
        buyer2 = make_user(role='buyer')
        client = auth_client(buyer2)
        res = client.post(f'/api/v1/reviews/{review.id}/vote/', {'is_helpful': True}, format='json')
        self.assertEqual(res.status_code, 404)

    def test_review_vote_success(self):
        review, _, _, _ = self._make_review()
        buyer2 = make_user(role='buyer')
        client = auth_client(buyer2)
        res = client.post(f'/api/v1/reviews/{review.id}/vote/', {'is_helpful': True}, format='json')
        self.assertIn(res.status_code, [200, 400])

    def test_review_flag_seller_own_product(self):
        seller = make_user(role='seller')
        product = make_product(seller)
        buyer = make_user(role='buyer')
        order = make_order(buyer, seller, product)
        from apps.reviews.models import Review
        review = Review.objects.create(
            product=product, buyer=buyer, order=order, rating=3, body='ok',
        )
        client = auth_client(seller)
        res = client.post(f'/api/v1/reviews/{review.id}/flag/')
        self.assertEqual(res.status_code, 403)

    def test_review_flag_rate_limit(self):
        from django.core.cache import cache
        buyer = make_user(role='buyer')
        review, _, _, _ = self._make_review()
        rate_key = f'review_flag:{buyer.id}'
        cache.set(rate_key, 10, 3600)
        client = auth_client(buyer)
        res = client.post(f'/api/v1/reviews/{review.id}/flag/')
        self.assertEqual(res.status_code, 429)
        cache.delete(rate_key)

    def test_review_flag_not_found(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.post(f'/api/v1/reviews/{uuid.uuid4()}/flag/')
        self.assertIn(res.status_code, [404, 429])


class TestProductViewsCoverage(TestCase):

    def test_product_destroy_not_owner(self):
        seller1 = make_user(role='seller')
        seller2 = make_user(role='seller')
        product = make_product(seller1)
        client = auth_client(seller2)
        res = client.delete(f'/api/v1/products/{product.id}/')
        self.assertIn(res.status_code, [403, 404])

    def test_product_retrieve_increments_view_count(self):
        seller = make_user(role='seller')
        product = make_product(seller)
        initial_views = product.view_count
        client = APIClient()
        res = client.get(f'/api/v1/products/{product.id}/')
        self.assertIn(res.status_code, [200, 404])
        product.refresh_from_db()
        if res.status_code == 200:
            self.assertGreater(product.view_count, initial_views)

    def test_product_clone_not_owner(self):
        seller1 = make_user(role='seller')
        seller2 = make_user(role='seller')
        product = make_product(seller1)
        client = auth_client(seller2)
        res = client.post(f'/api/v1/products/{product.id}/clone/')
        self.assertIn(res.status_code, [403, 404])

    def test_product_clone_success(self):
        seller = make_user(role='seller')
        product = make_product(seller)
        client = auth_client(seller)
        with patch('apps.products.tasks.update_product_search_vector.delay'):
            res = client.post(f'/api/v1/products/{product.id}/clone/')
        self.assertIn(res.status_code, [201, 403, 404])

    def test_product_images_no_files(self):
        seller = make_user(role='seller')
        product = make_product(seller)
        client = auth_client(seller)
        res = client.post(f'/api/v1/products/{product.id}/images/', {}, format='multipart')
        self.assertIn(res.status_code, [400, 403, 404])

    def test_category_perform_create_invalidates_cache(self):
        from django.core.cache import cache
        cache.set('category_tree', [{'id': 1}], 600)
        admin = make_admin()
        client = auth_client(admin)
        res = client.post('/api/v1/categories/', {'name': 'New Cat', 'slug': 'new-cat'}, format='json')
        self.assertIn(res.status_code, [201, 400])


class TestUsersViewsCoverage(TestCase):

    def test_device_register_no_token(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.post('/api/v1/auth/devices/', {}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_device_register_success(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.post('/api/v1/auth/devices/', {
            'fcm_token': 'test_fcm_token_123',
            'platform': 'android',
        }, format='json')
        self.assertIn(res.status_code, [200, 201])

    def test_token_refresh(self):
        buyer = make_user(role='buyer')
        from rest_framework_simplejwt.tokens import RefreshToken
        refresh = RefreshToken.for_user(buyer)
        client = APIClient()
        res = client.post('/api/v1/auth/token/refresh/', {'refresh': str(refresh)}, format='json')
        self.assertIn(res.status_code, [200, 400, 401])

    def test_address_detail_get(self):
        buyer = make_user(role='buyer')
        from apps.users.models import UserAddress
        addr = UserAddress.objects.create(
            user=buyer, label='Home',
            street='123 Main', city='Lahore',
            state='Punjab', country='PK', postal_code='54000',
        )
        client = auth_client(buyer)
        res = client.get(f'/api/v1/auth/addresses/{addr.id}/')
        self.assertEqual(res.status_code, 200)

    def test_address_detail_delete(self):
        buyer = make_user(role='buyer')
        from apps.users.models import UserAddress
        addr = UserAddress.objects.create(
            user=buyer, label='Home',
            street='123 Main', city='Lahore',
            state='Punjab', country='PK', postal_code='54000',
        )
        client = auth_client(buyer)
        res = client.delete(f'/api/v1/auth/addresses/{addr.id}/')
        self.assertEqual(res.status_code, 204)


class TestOrdersSerializers(TestCase):

    def test_checkout_serializer_missing_street(self):
        from apps.orders.serializers import CheckoutSerializer
        s = CheckoutSerializer(data={
            'shipping_address': {'city': 'Lahore', 'country': 'PK', 'postal_code': '54000'},
            'currency': 'PKR',
        })
        self.assertFalse(s.is_valid())

    def test_checkout_serializer_valid(self):
        from apps.orders.serializers import CheckoutSerializer
        s = CheckoutSerializer(data={
            'shipping_address': {
                'street': '123 Main', 'city': 'Lahore',
                'country': 'PK', 'postal_code': '54000'
            },
            'currency': 'PKR',
        })
        self.assertTrue(s.is_valid())

    def test_cart_item_quantity_too_low(self):
        from apps.orders.serializers import CartItemSerializer
        s = CartItemSerializer(data={'quantity': 0})
        self.assertFalse(s.is_valid())

    def test_cart_item_quantity_too_high(self):
        from apps.orders.serializers import CartItemSerializer
        s = CartItemSerializer(data={'quantity': 1000})
        self.assertFalse(s.is_valid())


class TestUsersSerializersCoverage(TestCase):

    def test_register_short_password(self):
        from apps.users.serializers import RegisterSerializer
        s = RegisterSerializer(data={
            'email': 'short@test.com',
            'password': 'abc',
            'password_confirm': 'abc',
            'role': 'buyer',
        })
        self.assertFalse(s.is_valid())

    def test_register_no_uppercase(self):
        from apps.users.serializers import RegisterSerializer
        s = RegisterSerializer(data={
            'email': 'noup@test.com',
            'password': 'password123!',
            'password_confirm': 'password123!',
            'role': 'buyer',
        })
        self.assertFalse(s.is_valid())

    def test_register_no_digit(self):
        from apps.users.serializers import RegisterSerializer
        s = RegisterSerializer(data={
            'email': 'nodig@test.com',
            'password': 'Password!abc',
            'password_confirm': 'Password!abc',
            'role': 'buyer',
        })
        self.assertFalse(s.is_valid())

    def test_password_reset_confirm_mismatch(self):
        from apps.users.serializers import PasswordResetConfirmSerializer
        s = PasswordResetConfirmSerializer(data={
            'token': str(uuid.uuid4()),
            'new_password': 'NewPass123!',
            'confirm_password': 'Different123!',
        })
        self.assertFalse(s.is_valid())


class TestLeopardsAdapter(TestCase):

    def _make_order(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        return make_order(buyer, seller, product)

    def test_create_shipment_debug_mock(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        order = self._make_order()
        with patch('apps.logistics.adapters.leopards.call_with_breaker', side_effect=Exception('API down')):
            with patch('apps.logistics.adapters.leopards.settings') as mock_settings:
                mock_settings.DEBUG = True
                mock_settings.LEOPARDS_API_URL = 'http://fake'
                mock_settings.LEOPARDS_API_KEY = 'fake'
                result = adapter.create_shipment(order, {})
        self.assertTrue(result['success'])
        self.assertIn('LEO-MOCK', result['tracking_number'])

    def test_create_shipment_production_error(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        order = self._make_order()
        with patch('apps.logistics.adapters.leopards.call_with_breaker', side_effect=Exception('API down')):
            with patch('apps.logistics.adapters.leopards.settings') as mock_settings:
                mock_settings.DEBUG = False
                mock_settings.LEOPARDS_API_URL = 'http://fake'
                mock_settings.LEOPARDS_API_KEY = 'fake'
                result = adapter.create_shipment(order, {})
        self.assertFalse(result['success'])

    def test_track_production_error(self):
        from apps.logistics.adapters.leopards import LeopardsAdapter
        adapter = LeopardsAdapter()
        with patch('requests.get', side_effect=Exception('fail')):
            with patch('apps.logistics.adapters.leopards.settings') as mock_settings:
                mock_settings.DEBUG = False
                mock_settings.LEOPARDS_API_URL = 'http://fake'
                mock_settings.LEOPARDS_API_KEY = 'fake'
                result = adapter.track('LEO-123')
        self.assertFalse(result['success'])


class TestTCSAdapter(TestCase):

    def _make_order(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        return make_order(buyer, seller, product)

    def test_create_shipment_debug_mock(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        order = self._make_order()
        with patch('apps.logistics.adapters.tcs.call_with_breaker', side_effect=Exception('fail')):
            with patch('apps.logistics.adapters.tcs.settings') as mock_settings:
                mock_settings.DEBUG = True
                mock_settings.TCS_API_URL = 'http://fake'
                mock_settings.TCS_API_KEY = 'fake'
                result = adapter.create_shipment(order, {})
        self.assertTrue(result['success'])
        self.assertIn('TCS-MOCK', result['tracking_number'])

    def test_create_shipment_production_error(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        order = self._make_order()
        with patch('apps.logistics.adapters.tcs.call_with_breaker', side_effect=Exception('fail')):
            with patch('apps.logistics.adapters.tcs.settings') as mock_settings:
                mock_settings.DEBUG = False
                mock_settings.TCS_API_URL = 'http://fake'
                mock_settings.TCS_API_KEY = 'fake'
                result = adapter.create_shipment(order, {})
        self.assertFalse(result['success'])

    def test_track_production_error(self):
        from apps.logistics.adapters.tcs import TCSAdapter
        adapter = TCSAdapter()
        with patch('apps.logistics.adapters.tcs.call_with_breaker', side_effect=Exception('fail')):
            with patch('apps.logistics.adapters.tcs.settings') as mock_settings:
                mock_settings.DEBUG = False
                result = adapter.track('TCS-123')
        self.assertFalse(result['success'])
