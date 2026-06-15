"""
Production-grade Task Tests
Covers: users tasks, orders tasks, payments tasks
"""
import uuid
from decimal import Decimal
from unittest.mock import patch, MagicMock
from django.test import TestCase
from django.utils import timezone


def make_user(role='buyer'):
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    return CustomUser.objects.create_user(
        email=f'{role}_{uid}@test.com',
        password='StrongPass123!',
        role=role, is_active=True,
    )


def make_order(buyer, status='new'):
    from apps.orders.models import Order
    return Order.objects.create(
        buyer=buyer, status=status,
        subtotal=Decimal('100.00'), total_amount=Decimal('100.00'),
        shipping_cost=Decimal('0'), discount_amount=Decimal('0'),
        tax_amount=Decimal('0'), currency='USD', shipping_address={},
        payment_intent_id=f'pi_{uuid.uuid4().hex[:8]}',
        seller_confirmation_deadline=timezone.now() - timezone.timedelta(hours=1),
    )


def make_order_with_item(buyer):
    from apps.orders.models import OrderItem
    from apps.products.models import Product, Category
    seller = make_user(role='seller')
    uid = uuid.uuid4().hex[:6]
    cat = Category.objects.create(name=f'Cat{uid}')
    product = Product.objects.create(
        seller=seller, category=cat,
        title=f'Product {uid}', description='',
        price=Decimal('100.00'), stock=10, is_active=True,
    )
    order = make_order(buyer)
    OrderItem.objects.create(
        order=order, product=product,
        quantity=2, unit_price=Decimal('100.00'),
        seller_id=seller.id,
        product_snapshot={'title': product.title},
    )
    return order, product


# ═══════════════════════════ Users Tasks ═══════════════════════════

class TestUsersTasks(TestCase):

    @patch('apps.users.tasks.send_mail')
    def test_send_verification_email(self, mock_mail):
        from apps.users.tasks import send_verification_email
        user = make_user()
        send_verification_email(str(user.id), str(uuid.uuid4()))
        mock_mail.assert_called_once()
        call_kwargs = mock_mail.call_args
        self.assertIn(user.email, str(call_kwargs))

    @patch('apps.users.tasks.send_mail')
    def test_send_verification_email_nonexistent_user(self, mock_mail):
        from apps.users.tasks import send_verification_email
        # Should raise (user not found) and retry
        with self.assertRaises(Exception):
            send_verification_email(str(uuid.uuid4()), str(uuid.uuid4()))

    @patch('apps.users.tasks.send_mail')
    def test_send_password_reset_email(self, mock_mail):
        from apps.users.tasks import send_password_reset_email
        user = make_user()
        send_password_reset_email(str(user.id), str(uuid.uuid4()))
        mock_mail.assert_called_once()
        self.assertIn('reset', mock_mail.call_args[1]['subject'].lower())

    def test_async_pii_wipe_anonymises_user(self):
        from apps.users.tasks import async_pii_wipe
        user = make_user()
        original_email = user.email
        async_pii_wipe(str(user.id))
        user.refresh_from_db()
        self.assertNotEqual(user.email, original_email)
        self.assertIn('deleted', user.email)
        self.assertFalse(user.is_active)

    def test_async_pii_wipe_deletes_addresses(self):
        from apps.users.tasks import async_pii_wipe
        from apps.users.models import UserAddress
        user = make_user()
        UserAddress.objects.create(
            user=user, label='Home',
            street='123 St', city='City',
            country='PK', postal_code='12345',
        )
        async_pii_wipe(str(user.id))
        self.assertEqual(UserAddress.objects.filter(user=user).count(), 0)

    def test_cleanup_expired_tokens(self):
        from apps.users.tasks import cleanup_expired_tokens
        # Should not raise
        result = cleanup_expired_tokens()
        self.assertIsInstance(result, int)

    def test_clear_expired_sessions(self):
        from apps.users.tasks import clear_expired_sessions
        result = clear_expired_sessions()
        self.assertIsInstance(result, int)


# ═══════════════════════════ Orders Tasks ═══════════════════════════

class TestOrdersTasks(TestCase):

    def test_auto_cancel_specific_expired_order(self):
        from apps.orders.tasks import auto_cancel_unconfirmed_orders
        from apps.orders.models import Order
        buyer = make_user()
        order, product = make_order_with_item(buyer)
        initial_stock = product.stock
        auto_cancel_unconfirmed_orders(str(order.id))
        order.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')
        product.refresh_from_db()
        self.assertEqual(product.stock, initial_stock + 2)

    def test_auto_cancel_does_not_cancel_confirmed_order(self):
        from apps.orders.tasks import auto_cancel_unconfirmed_orders
        buyer = make_user()
        order, _ = make_order_with_item(buyer)
        order.status = 'confirmed'
        order.save()
        auto_cancel_unconfirmed_orders(str(order.id))
        order.refresh_from_db()
        self.assertEqual(order.status, 'confirmed')

    def test_auto_cancel_sweep_cancels_all_expired(self):
        from apps.orders.tasks import auto_cancel_unconfirmed_orders
        from apps.orders.models import Order
        buyer = make_user()
        order1, _ = make_order_with_item(buyer)
        order2, _ = make_order_with_item(buyer)
        auto_cancel_unconfirmed_orders()
        order1.refresh_from_db()
        order2.refresh_from_db()
        self.assertEqual(order1.status, 'cancelled')
        self.assertEqual(order2.status, 'cancelled')

    def test_auto_cancel_nonexistent_order_does_not_raise(self):
        from apps.orders.tasks import auto_cancel_unconfirmed_orders
        # Should not raise
        auto_cancel_unconfirmed_orders(str(uuid.uuid4()))

    def test_stock_restored_on_auto_cancel(self):
        from apps.orders.tasks import auto_cancel_unconfirmed_orders
        from apps.products.models import Product
        buyer = make_user()
        order, product = make_order_with_item(buyer)
        stock_before = product.stock
        auto_cancel_unconfirmed_orders(str(order.id))
        product.refresh_from_db()
        self.assertEqual(product.stock, stock_before + 2)


# ═══════════════════════════ Payments Tasks ═══════════════════════════

class TestPaymentsTasks(TestCase):

    def test_release_escrow_changes_status_to_released(self):
        from apps.payments.tasks import release_escrow
        from apps.payments.models import Payment, Escrow
        buyer = make_user()
        seller = make_user(role='seller')
        order = make_order(buyer)
        payment = Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref=f'pi_{uuid.uuid4().hex[:8]}',
            amount=Decimal('100.00'), currency='USD',
            status=Payment.STATUS_COMPLETED,
        )
        escrow = Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('100.00'), currency='USD',
            status=Escrow.STATUS_HELD,
        )
        release_escrow(str(escrow.id))
        escrow.refresh_from_db()
        self.assertEqual(escrow.status, Escrow.STATUS_RELEASED)

    def test_release_escrow_already_released_does_not_raise(self):
        from apps.payments.tasks import release_escrow
        from apps.payments.models import Payment, Escrow
        buyer = make_user()
        seller = make_user(role='seller')
        order = make_order(buyer)
        payment = Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref=f'pi_{uuid.uuid4().hex[:8]}',
            amount=Decimal('100.00'), currency='USD',
            status=Payment.STATUS_COMPLETED,
        )
        escrow = Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('100.00'), currency='USD',
            status=Escrow.STATUS_RELEASED,
        )
        # Should not raise
        release_escrow(str(escrow.id))

    def test_release_escrow_nonexistent_does_not_raise(self):
        from apps.payments.tasks import release_escrow
        release_escrow(999999)

    @patch('apps.payments.stripe_adapter.create_payout')
    @patch('apps.notifications.services.send_notification')
    def test_process_weekly_payouts_pays_released_escrows(
        self, mock_notif, mock_stripe
    ):
        from apps.payments.tasks import process_weekly_payouts
        from apps.payments.models import Payment, Escrow, Payout
        import datetime
        buyer = make_user()
        seller = make_user(role='seller')
        seller.stripe_account_id = f'acct_{uuid.uuid4().hex[:8]}'
        seller.save(update_fields=['stripe_account_id'])
        order = make_order(buyer, status='delivered')
        payment = Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref=f'pi_{uuid.uuid4().hex[:8]}',
            amount=Decimal('100.00'), currency='USD',
            status=Payment.STATUS_COMPLETED,
        )
        escrow = Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('100.00'), currency='USD',
            status=Escrow.STATUS_RELEASED,
            release_scheduled_at=timezone.now() - timezone.timedelta(days=4),
            released_at=timezone.now() - timezone.timedelta(days=1),
        )
        transfer_id = f'tr_{uuid.uuid4().hex[:8]}'
        mock_stripe.return_value = {
            'success': True,
            'transfer': {'id': transfer_id}
        }
        process_weekly_payouts()
        escrow.refresh_from_db()
        self.assertEqual(escrow.status, Escrow.STATUS_PAID)
        payout = Payout.objects.get(seller=seller)
        self.assertEqual(payout.status, Payout.STATUS_COMPLETED)
        self.assertEqual(payout.gateway_ref, transfer_id)

    @patch('apps.payments.stripe_adapter.create_payout')
    def test_process_weekly_payouts_handles_stripe_failure(self, mock_stripe):
        from apps.payments.tasks import process_weekly_payouts
        from apps.payments.models import Payment, Escrow
        buyer = make_user()
        seller = make_user(role='seller')
        seller.stripe_account_id = f'acct_{uuid.uuid4().hex[:8]}'
        seller.save(update_fields=['stripe_account_id'])
        order = make_order(buyer, status='delivered')
        payment = Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref=f'pi_{uuid.uuid4().hex[:8]}',
            amount=Decimal('100.00'), currency='USD',
            status=Payment.STATUS_COMPLETED,
        )
        escrow = Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('100.00'), currency='USD',
            status=Escrow.STATUS_RELEASED,
            release_scheduled_at=timezone.now() - timezone.timedelta(days=4),
            released_at=timezone.now() - timezone.timedelta(days=1),
        )
        mock_stripe.side_effect = Exception('Stripe API error')
        process_weekly_payouts()
        escrow.refresh_from_db()
        self.assertEqual(escrow.status, Escrow.STATUS_RELEASED)

    @patch('apps.payments.stripe_adapter.create_payout')
    def test_process_weekly_payouts_skips_seller_without_stripe_account(
        self, mock_stripe
    ):
        from apps.payments.tasks import process_weekly_payouts
        from apps.payments.models import Payment, Escrow
        buyer = make_user()
        seller = make_user(role='seller')
        # No stripe_account_id
        order = make_order(buyer, status='delivered')
        payment = Payment.objects.create(
            order=order, gateway='stripe',
            gateway_ref=f'pi_{uuid.uuid4().hex[:8]}',
            amount=Decimal('100.00'), currency='USD',
            status=Payment.STATUS_COMPLETED,
        )
        escrow = Escrow.objects.create(
            payment=payment, seller=seller,
            amount=Decimal('100.00'), currency='USD',
            status=Escrow.STATUS_RELEASED,
            release_scheduled_at=timezone.now() - timezone.timedelta(days=4),
            released_at=timezone.now() - timezone.timedelta(days=1),
        )
        process_weekly_payouts()
        mock_stripe.assert_not_called()

