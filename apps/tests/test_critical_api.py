"""
Critical API Tests — Production Confidence Suite
Covers: Auth, Orders, Payments — the paths that if broken mean app is down.
"""
import uuid
import json
from decimal import Decimal
from unittest.mock import patch
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from django.utils import timezone


# ─────────────────────────── Helpers ───────────────────────────

def make_user(role='buyer', verified=True, active=True):
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    user = CustomUser.objects.create_user(
        email=f'{role}_{uid}@test.com',
        password='StrongPass123!',
        role=role,
        is_active=active,
    )
    if verified:
        user.is_verified = True
        user.save(update_fields=['is_verified'])
    return user


def auth_client(user):
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    refresh = RefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(refresh.access_token)}')
    return client


def make_product(seller=None, price=Decimal('100.00'), stock=10):
    from apps.products.models import Product, Category
    if seller is None:
        seller = make_user(role='seller')
    uid = uuid.uuid4().hex[:6]
    cat = Category.objects.create(name=f'Cat{uid}')
    return Product.objects.create(
        seller=seller, category=cat,
        title=f'Product {uid}',
        description='Test product',
        price=price, stock=stock, is_active=True,
    )


def make_order(buyer, status='new', total=Decimal('100.00')):
    from apps.orders.models import Order
    return Order.objects.create(
        buyer=buyer, status=status,
        subtotal=total, total_amount=total,
        shipping_cost=Decimal('0'),
        discount_amount=Decimal('0'),
        tax_amount=Decimal('0'),
        currency='USD',
        shipping_address={'city': 'Lahore'},
        payment_intent_id=f'pi_{uuid.uuid4().hex[:8]}',
    )


def make_order_with_item(buyer, seller=None):
    from apps.orders.models import OrderItem
    if seller is None:
        seller = make_user(role='seller')
    product = make_product(seller=seller)
    order = make_order(buyer)
    OrderItem.objects.create(
        order=order, product=product,
        quantity=1, unit_price=product.price,
        seller_id=seller.id,
        product_snapshot={'title': product.title},
    )
    return order, product, seller


# ═══════════════════════════════════════════════════════════════
# AUTH TESTS
# ═══════════════════════════════════════════════════════════════

class TestRegister(TestCase):

    @patch('apps.users.tasks.send_verification_email.delay')
    def test_register_buyer_success(self, mock_task):
        client = APIClient()
        uid = uuid.uuid4().hex[:8]
        res = client.post('/api/v1/auth/register/', {
            'email': f'buyer_{uid}@test.com',
            'password': 'StrongPass123!',
            'password_confirm': 'StrongPass123!',
            'role': 'buyer',
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data['success'])
        self.assertIn('user_id', res.data['data'])
        mock_task.assert_called_once()

    @patch('apps.users.tasks.send_verification_email.delay')
    def test_register_seller_success(self, mock_task):
        client = APIClient()
        uid = uuid.uuid4().hex[:8]
        res = client.post('/api/v1/auth/register/', {
            'email': f'seller_{uid}@test.com',
            'password': 'StrongPass123!',
            'password_confirm': 'StrongPass123!',
            'role': 'seller',
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data['success'])

    def test_register_duplicate_email_fails(self):
        user = make_user()
        client = APIClient()
        res = client.post('/api/v1/auth/register/', {
            'email': user.email,
            'password': 'StrongPass123!',
            'role': 'buyer',
        }, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertFalse(res.data['success'])

    def test_register_missing_email_fails(self):
        client = APIClient()
        res = client.post('/api/v1/auth/register/', {
            'password': 'StrongPass123!',
            'role': 'buyer',
        }, format='json')
        self.assertEqual(res.status_code, 400)

    def test_register_weak_password_fails(self):
        client = APIClient()
        uid = uuid.uuid4().hex[:8]
        res = client.post('/api/v1/auth/register/', {
            'email': f'weak_{uid}@test.com',
            'password': '123',
            'role': 'buyer',
        }, format='json')
        self.assertEqual(res.status_code, 400)


class TestLogin(TestCase):

    def test_login_success_returns_token(self):
        user = make_user()
        client = APIClient()
        res = client.post('/api/v1/auth/login/', {
            'email': user.email,
            'password': 'StrongPass123!',
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertIn('access_token', res.data['data'])

    def test_login_wrong_password_fails(self):
        user = make_user()
        client = APIClient()
        res = client.post('/api/v1/auth/login/', {
            'email': user.email,
            'password': 'WrongPassword!',
        }, format='json')
        self.assertEqual(res.status_code, 401)
        self.assertFalse(res.data['success'])

    def test_login_nonexistent_user_fails(self):
        client = APIClient()
        res = client.post('/api/v1/auth/login/', {
            'email': 'nobody@nowhere.com',
            'password': 'StrongPass123!',
        }, format='json')
        self.assertEqual(res.status_code, 401)

    def test_login_inactive_user_fails(self):
        user = make_user(active=False)
        client = APIClient()
        res = client.post('/api/v1/auth/login/', {
            'email': user.email,
            'password': 'StrongPass123!',
        }, format='json')
        self.assertEqual(res.status_code, 401)

    def test_login_sets_refresh_cookie(self):
        user = make_user()
        client = APIClient()
        res = client.post('/api/v1/auth/login/', {
            'email': user.email,
            'password': 'StrongPass123!',
        }, format='json')
        self.assertIn('refresh_token', res.cookies)


class TestProfile(TestCase):

    def test_get_profile_authenticated(self):
        user = make_user()
        client = auth_client(user)
        res = client.get('/api/v1/auth/me/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['data']['email'], user.email)

    def test_get_profile_unauthenticated_fails(self):
        client = APIClient()
        res = client.get('/api/v1/auth/me/')
        self.assertEqual(res.status_code, 401)

    def test_patch_profile_updates_display_name(self):
        user = make_user()
        client = auth_client(user)
        res = client.patch('/api/v1/auth/me/', {
            'display_name': 'New Name'
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['data']['display_name'], 'New Name')


class TestEmailVerification(TestCase):

    def test_verify_email_valid_token(self):
        from apps.users.models import EmailVerificationToken
        user = make_user(verified=False)
        user.is_verified = False
        user.save()
        token = EmailVerificationToken.objects.create(user=user)
        client = APIClient()
        res = client.get(f'/api/v1/auth/verify-email/{token.token}/')
        self.assertEqual(res.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.is_verified)

    def test_verify_email_invalid_token_fails(self):
        client = APIClient()
        res = client.get(f'/api/v1/auth/verify-email/{__import__("uuid").uuid4()}/')
        self.assertEqual(res.status_code, 400)

    def test_verify_email_used_token_fails(self):
        from apps.users.models import EmailVerificationToken
        user = make_user(verified=False)
        token = EmailVerificationToken.objects.create(user=user, is_used=True)
        client = APIClient()
        res = client.get(f'/api/v1/auth/verify-email/{token.token}/')
        self.assertEqual(res.status_code, 400)


class TestLogout(TestCase):

    def test_logout_success(self):
        user = make_user()
        from rest_framework_simplejwt.tokens import RefreshToken
        refresh = RefreshToken.for_user(user)
        client = auth_client(user)
        res = client.post('/api/v1/auth/logout/', {
            'refresh': str(refresh)
        }, format='json')
        self.assertEqual(res.status_code, 200)

    def test_logout_unauthenticated_fails(self):
        client = APIClient()
        res = client.post('/api/v1/auth/logout/')
        self.assertEqual(res.status_code, 401)


class TestPasswordReset(TestCase):

    @patch('apps.users.views.send_password_reset_email.delay')
    def test_password_reset_request_existing_user(self, mock_task):
        user = make_user()
        client = APIClient()
        res = client.post('/api/v1/auth/password/reset/', {
            'email': user.email
        }, format='json')
        self.assertEqual(res.status_code, 200)
        mock_task.assert_called_once()

    @patch('apps.users.views.send_password_reset_email.delay')
    def test_password_reset_request_nonexistent_email_still_200(self, mock_task):
        """Prevents email enumeration — always returns 200."""
        client = APIClient()
        res = client.post('/api/v1/auth/password/reset/', {
            'email': 'nobody@nowhere.com'
        }, format='json')
        self.assertEqual(res.status_code, 200)
        mock_task.assert_not_called()

    def test_password_reset_confirm_success(self):
        from apps.users.models import PasswordResetToken
        user = make_user()
        token = PasswordResetToken.objects.create(user=user)
        client = APIClient()
        res = client.post('/api/v1/auth/password/reset/confirm/', {
            'token': str(token.token),
            'new_password': 'NewStrongPass456!',
            'confirm_password': 'NewStrongPass456!',
        }, format='json')
        self.assertEqual(res.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password('NewStrongPass456!'))

    def test_password_reset_confirm_used_token_fails(self):
        from apps.users.models import PasswordResetToken
        user = make_user()
        token = PasswordResetToken.objects.create(user=user, is_used=True)
        client = APIClient()
        res = client.post('/api/v1/auth/password/reset/confirm/', {
            'token': str(token.token),
            'new_password': 'NewStrongPass456!',
            'confirm_password': 'NewStrongPass456!',
        }, format='json')
        self.assertEqual(res.status_code, 400)


# ═══════════════════════════════════════════════════════════════
# CART & ORDER TESTS
# ═══════════════════════════════════════════════════════════════

class TestCart(TestCase):

    def test_get_cart_unauthenticated(self):
        client = APIClient()
        res = client.get('/api/v1/cart/')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['success'])

    def test_get_cart_authenticated(self):
        user = make_user()
        client = auth_client(user)
        res = client.get('/api/v1/cart/')
        self.assertEqual(res.status_code, 200)

    def test_add_item_to_cart(self):
        user = make_user()
        product = make_product()
        client = auth_client(user)
        res = client.post('/api/v1/cart/items/', {
            'product_id': str(product.id),
            'quantity': 2,
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data['success'])

    def test_add_nonexistent_product_fails(self):
        user = make_user()
        client = auth_client(user)
        res = client.post('/api/v1/cart/items/', {
            'product_id': str(uuid.uuid4()),
            'quantity': 1,
        }, format='json')
        self.assertEqual(res.status_code, 404)

    def test_add_item_exceeds_stock_fails(self):
        user = make_user()
        product = make_product(stock=2)
        client = auth_client(user)
        res = client.post('/api/v1/cart/items/', {
            'product_id': str(product.id),
            'quantity': 99,
        }, format='json')
        self.assertEqual(res.status_code, 422)

    def test_clear_cart(self):
        user = make_user()
        product = make_product()
        client = auth_client(user)
        client.post('/api/v1/cart/items/', {
            'product_id': str(product.id),
            'quantity': 1,
        }, format='json')
        res = client.delete('/api/v1/cart/')
        self.assertEqual(res.status_code, 200)


class TestOrderViews(TestCase):

    def test_list_orders_buyer(self):
        buyer = make_user()
        make_order(buyer)
        client = auth_client(buyer)
        res = client.get('/api/v1/orders/')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['success'])
        self.assertGreaterEqual(len(res.data['data']), 1)

    def test_list_orders_unauthenticated_fails(self):
        client = APIClient()
        res = client.get('/api/v1/orders/')
        self.assertEqual(res.status_code, 401)

    def test_get_order_detail_owner(self):
        buyer = make_user()
        order, _, _ = make_order_with_item(buyer)
        client = auth_client(buyer)
        res = client.get(f'/api/v1/orders/{order.id}/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['data']['id'], str(order.id))

    def test_get_order_detail_wrong_user_fails(self):
        buyer = make_user()
        other = make_user()
        order, _, _ = make_order_with_item(buyer)
        client = auth_client(other)
        res = client.get(f'/api/v1/orders/{order.id}/')
        self.assertEqual(res.status_code, 404)

    def test_cancel_order_new_status(self):
        buyer = make_user(role='buyer')
        order, _, _ = make_order_with_item(buyer)
        client = auth_client(buyer)
        res = client.post(f'/api/v1/orders/{order.id}/cancel/')
        self.assertEqual(res.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')

    def test_cancel_order_shipped_fails(self):
        buyer = make_user(role='buyer')
        order, _, _ = make_order_with_item(buyer)
        order.status = 'shipped'
        order.save()
        client = auth_client(buyer)
        res = client.post(f'/api/v1/orders/{order.id}/cancel/')
        self.assertEqual(res.status_code, 422)

    def test_cancel_other_users_order_fails(self):
        buyer = make_user(role='buyer')
        other = make_user(role='buyer')
        order, _, _ = make_order_with_item(buyer)
        client = auth_client(other)
        res = client.post(f'/api/v1/orders/{order.id}/cancel/')
        self.assertEqual(res.status_code, 404)


class TestOrderStatusUpdate(TestCase):

    def test_seller_confirms_own_order(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        order, _, _ = make_order_with_item(buyer, seller=seller)
        client = auth_client(seller)
        res = client.patch(f'/api/v1/orders/{order.id}/status/', {
            'status': 'confirmed'
        }, format='json')
        self.assertEqual(res.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, 'confirmed')

    def test_seller_cannot_update_other_sellers_order(self):
        buyer = make_user(role='buyer')
        seller1 = make_user(role='seller')
        seller2 = make_user(role='seller')
        order, _, _ = make_order_with_item(buyer, seller=seller1)
        client = auth_client(seller2)
        res = client.patch(f'/api/v1/orders/{order.id}/status/', {
            'status': 'confirmed'
        }, format='json')
        self.assertEqual(res.status_code, 403)

    def test_buyer_cannot_update_order_status(self):
        buyer = make_user(role='buyer')
        order, _, _ = make_order_with_item(buyer)
        client = auth_client(buyer)
        res = client.patch(f'/api/v1/orders/{order.id}/status/', {
            'status': 'confirmed'
        }, format='json')
        self.assertEqual(res.status_code, 403)

    def test_invalid_transition_fails(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        order, _, _ = make_order_with_item(buyer, seller=seller)
        client = auth_client(seller)
        res = client.patch(f'/api/v1/orders/{order.id}/status/', {
            'status': 'delivered'
        }, format='json')
        self.assertEqual(res.status_code, 422)


class TestReturnRequest(TestCase):

    def test_return_delivered_order(self):
        buyer = make_user(role='buyer')
        order, _, _ = make_order_with_item(buyer)
        order.status = 'delivered'
        order.save()
        client = auth_client(buyer)
        res = client.post(f'/api/v1/orders/{order.id}/return/', {
            'reason': 'Item was damaged'
        }, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data['success'])

    def test_return_non_delivered_order_fails(self):
        buyer = make_user(role='buyer')
        order, _, _ = make_order_with_item(buyer)
        client = auth_client(buyer)
        res = client.post(f'/api/v1/orders/{order.id}/return/', {
            'reason': 'Changed mind'
        }, format='json')
        self.assertEqual(res.status_code, 422)

    def test_return_without_reason_fails(self):
        buyer = make_user(role='buyer')
        order, _, _ = make_order_with_item(buyer)
        order.status = 'delivered'
        order.save()
        client = auth_client(buyer)
        res = client.post(f'/api/v1/orders/{order.id}/return/', {}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_duplicate_return_fails(self):
        buyer = make_user(role='buyer')
        order, _, _ = make_order_with_item(buyer)
        order.status = 'delivered'
        order.save()
        client = auth_client(buyer)
        client.post(f'/api/v1/orders/{order.id}/return/', {
            'reason': 'First request'
        }, format='json')
        res = client.post(f'/api/v1/orders/{order.id}/return/', {
            'reason': 'Second request'
        }, format='json')
        self.assertEqual(res.status_code, 409)


class TestCouponValidation(TestCase):

    def test_valid_coupon_returns_discount(self):
        from apps.orders.models import Coupon
        uid = uuid.uuid4().hex[:6]
        coupon = Coupon.objects.create(
            code=f'TEST{uid}',
            discount_type='percent',
            discount_value=Decimal('10.00'),
            is_active=True,
            expiry_date=timezone.now() + timezone.timedelta(days=30),
        )
        client = APIClient()
        res = client.post('/api/v1/payments/coupons/validate/', {
            'code': coupon.code,
            'order_total': '200.00',
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['data']['discount_amount'], '20.00')

    def test_invalid_coupon_code_fails(self):
        client = APIClient()
        res = client.post('/api/v1/payments/coupons/validate/', {
            'code': 'NONEXISTENT',
            'order_total': '200.00',
        }, format='json')
        self.assertEqual(res.status_code, 404)

    def test_expired_coupon_fails(self):
        from apps.orders.models import Coupon
        uid = uuid.uuid4().hex[:6]
        coupon = Coupon.objects.create(
            code=f'EXP{uid}',
            discount_type='flat',
            discount_value=Decimal('10.00'),
            is_active=True,
            expiry_date=timezone.now() - timezone.timedelta(days=1),
        )
        client = APIClient()
        res = client.post('/api/v1/payments/coupons/validate/', {
            'code': coupon.code,
            'order_total': '200.00',
        }, format='json')
        self.assertEqual(res.status_code, 422)


# ═══════════════════════════════════════════════════════════════
# PAYMENTS WEBHOOK TESTS
# ═══════════════════════════════════════════════════════════════

class TestStripeWebhook(TestCase):

    def _make_order(self):
        from apps.orders.models import Order, OrderItem
        buyer = make_user()
        seller = make_user(role='seller')
        product = make_product(seller=seller)
        pi_id = f'pi_{uuid.uuid4().hex[:8]}'
        order = Order.objects.create(
            buyer=buyer, status='new',
            payment_intent_id=pi_id,
            subtotal=Decimal('100.00'),
            total_amount=Decimal('100.00'),
            shipping_cost=Decimal('0'),
            discount_amount=Decimal('0'),
            tax_amount=Decimal('0'),
            currency='USD',
            shipping_address={},
        )
        OrderItem.objects.create(
            order=order, product=product,
            quantity=1, unit_price=Decimal('100.00'),
            seller_id=seller.id,
            product_snapshot={'title': product.title},
        )
        return order, pi_id, seller

    def test_invalid_signature_returns_400(self):
        client = APIClient()
        res = client.post(
            '/api/v1/payments/webhook/stripe/',
            data=json.dumps({'type': 'payment_intent.succeeded'}),
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 400)

    @patch('apps.payments.views.stripe_verify')
    @patch('apps.payments.tasks.generate_and_email_invoice.delay')
    @patch('apps.notifications.services.send_notification')
    def test_payment_success_creates_payment_and_escrow(
        self, mock_notif, mock_task, mock_verify
    ):
        from apps.payments.models import Payment, Escrow
        order, pi_id, seller = self._make_order()
        event = {
            'type': 'payment_intent.succeeded',
            'data': {'object': {'id': pi_id, 'amount': 10000, 'currency': 'usd'}},
        }
        mock_verify.return_value = {'success': True, 'event': event}
        client = APIClient()
        res = client.post(
            '/api/v1/payments/webhook/stripe/',
            data=json.dumps(event),
            content_type='application/json',
            HTTP_STRIPE_SIGNATURE='valid',
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(Payment.objects.filter(gateway_ref=pi_id).exists())
        self.assertTrue(Escrow.objects.filter(seller=seller).exists())
        order.refresh_from_db()
        self.assertEqual(order.status, 'confirmed')

    @patch('apps.payments.views.stripe_verify')
    @patch('apps.notifications.services.send_notification')
    def test_duplicate_webhook_returns_already_processed(
        self, mock_notif, mock_verify
    ):
        from apps.payments.models import WebhookLog
        pi_id = f'pi_{uuid.uuid4().hex[:8]}'
        event = {
            'type': 'payment_intent.succeeded',
            'data': {'object': {'id': pi_id, 'amount': 10000, 'currency': 'usd'}},
        }
        WebhookLog.objects.create(
            gateway='stripe',
            event_type='payment_intent.succeeded',
            gateway_ref=pi_id,
            payload=event,
            processed=True,
        )
        mock_verify.return_value = {'success': True, 'event': event}
        client = APIClient()
        res = client.post(
            '/api/v1/payments/webhook/stripe/',
            data=json.dumps(event),
            content_type='application/json',
            HTTP_STRIPE_SIGNATURE='valid',
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['status'], 'already_processed')

    @patch('apps.payments.views.stripe_verify')
    @patch('apps.notifications.services.send_notification')
    def test_refund_webhook_updates_payment_and_escrow(
        self, mock_notif, mock_verify
    ):
        from apps.payments.models import Payment, Escrow
        order, pi_id, seller = self._make_order()
        payment = Payment.objects.create(
            order=order, gateway='stripe', gateway_ref=pi_id,
            amount=Decimal('100.00'), currency='USD',
            status=Payment.STATUS_COMPLETED,
        )
        Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('100.00'), currency='USD',
            status=Escrow.STATUS_HELD,
        )
        event = {
            'type': 'charge.refunded',
            'data': {'object': {'payment_intent': pi_id}},
        }
        mock_verify.return_value = {'success': True, 'event': event}
        client = APIClient()
        res = client.post(
            '/api/v1/payments/webhook/stripe/',
            data=json.dumps(event),
            content_type='application/json',
            HTTP_STRIPE_SIGNATURE='valid',
        )
        self.assertEqual(res.status_code, 200)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.STATUS_REFUNDED)

    @patch('apps.payments.views.stripe_verify')
    @patch('apps.notifications.services.send_notification')
    def test_refund_does_not_overwrite_paid_escrow(
        self, mock_notif, mock_verify
    ):
        """BUG-4: refund must not overwrite already-paid escrow."""
        from apps.payments.models import Payment, Escrow
        order, pi_id, seller = self._make_order()
        payment = Payment.objects.create(
            order=order, gateway='stripe', gateway_ref=pi_id,
            amount=Decimal('100.00'), currency='USD',
            status=Payment.STATUS_COMPLETED,
        )
        Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('100.00'), currency='USD',
            status=Escrow.STATUS_PAID,
        )
        event = {
            'type': 'charge.refunded',
            'data': {'object': {'payment_intent': pi_id}},
        }
        mock_verify.return_value = {'success': True, 'event': event}
        client = APIClient()
        client.post(
            '/api/v1/payments/webhook/stripe/',
            data=json.dumps(event),
            content_type='application/json',
            HTTP_STRIPE_SIGNATURE='valid',
        )
        escrow = Escrow.objects.get(payment=payment)
        self.assertEqual(escrow.status, Escrow.STATUS_PAID)


class TestPayoutView(TestCase):

    def test_seller_can_list_own_payouts(self):
        from apps.payments.models import Payment, Escrow, Payout
        seller = make_user(role='seller')
        buyer = make_user(role='buyer')
        order = make_order(buyer)
        payment = Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref=f'pi_{uuid.uuid4().hex[:8]}',
            amount=Decimal('100.00'), currency='USD',
            status=Payment.STATUS_COMPLETED,
        )
        import datetime
        Payout.objects.create(
            seller=seller, amount=Decimal('90.00'),
            currency='USD', status=Payout.STATUS_COMPLETED,
            gateway='stripe', gateway_ref='tr_test',
            scheduled_date=datetime.date.today(),
        )
        client = auth_client(seller)
        res = client.get('/api/v1/seller/payouts/')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['success'])

    def test_buyer_cannot_access_payouts(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.get('/api/v1/seller/payouts/')
        self.assertEqual(res.status_code, 403)

    def test_unauthenticated_cannot_access_payouts(self):
        client = APIClient()
        res = client.get('/api/v1/seller/payouts/')
        self.assertEqual(res.status_code, 401)

