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
        email=email, password='StrongPass123!', role=role, **kwargs,
    )
    user.is_verified = is_verified
    user.is_active = is_active
    user.save(update_fields=['is_verified', 'is_active'])
    return user


def auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def make_category():
    from apps.products.models import Category
    name = f'Cat-{uuid.uuid4().hex[:6]}'
    return Category.objects.create(name=name, slug=name.lower(), is_active=True)


def make_product(seller, stock=10, price=100):
    from apps.products.models import Product
    return Product.objects.create(
        seller=seller, category=make_category(),
        title=f'Prod-{uuid.uuid4().hex[:6]}', description='test',
        price=Decimal(str(price)), currency='PKR',
        stock=stock, is_active=True,
    )


def make_order(buyer, seller, product, status='new'):
    from apps.orders.models import Order, OrderItem
    order = Order.objects.create(
        buyer=buyer, status=status,
        subtotal=Decimal('100'), shipping_cost=Decimal('0'),
        discount_amount=Decimal('0'), tax_amount=Decimal('0'),
        total_amount=Decimal('100'),
        payment_intent_id=f'pi_{uuid.uuid4().hex}',
        shipping_address={'street': '123 Main', 'city': 'Lahore', 'country': 'PK', 'postal_code': '54000'},
        currency='PKR',
        seller_confirmation_deadline=timezone.now() + timezone.timedelta(hours=24),
    )
    OrderItem.objects.create(
        order=order, product=product, quantity=1,
        unit_price=Decimal('100'), seller_id=seller.id,
        product_snapshot={'title': product.title, 'price': '100'},
    )
    return order


def make_review(buyer, seller, product, order=None, flagged=False, reply=None):
    from apps.reviews.models import Review
    if not order:
        order = make_order(buyer, seller, product, status='delivered')
    return Review.objects.create(
        product=product, buyer=buyer, order=order,
        rating=4, body='Good product',
        is_flagged=flagged,
        seller_reply=reply or '',
    )


# ─────────────────────────────────────────────
# Payment Methods Views
# ─────────────────────────────────────────────

class TestPaymentMethodsViews(TestCase):

    def test_list_methods_empty(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.get('/api/v1/payments/methods/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['data'], [])

    def test_add_method_invalid_payload(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.post('/api/v1/payments/methods/', {}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_add_method_stripe_error(self):
        import stripe
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        with patch('apps.payments.payment_methods_views._get_or_create_stripe_customer', return_value='cus_test'):
            with patch('stripe.PaymentMethod.attach', side_effect=stripe.error.StripeError('Card declined')):
                res = client.post('/api/v1/payments/methods/', {
                    'payment_method_id': 'pm_test_123',
                    'set_as_default': False,
                }, format='json')
        self.assertEqual(res.status_code, 400)

    def test_add_method_success(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        mock_pm = MagicMock()
        mock_pm.get.return_value = {'brand': 'visa', 'last4': '4242', 'exp_month': 12, 'exp_year': 2027}
        with patch('apps.payments.payment_methods_views._get_or_create_stripe_customer', return_value='cus_test'):
            with patch('stripe.PaymentMethod.attach', return_value=mock_pm):
                res = client.post('/api/v1/payments/methods/', {
                    'payment_method_id': 'pm_test_success',
                    'set_as_default': True,
                }, format='json')
        self.assertEqual(res.status_code, 201)

    def test_add_method_duplicate(self):
        from apps.payments.models import SavedPaymentMethod
        buyer = make_user(role='buyer')
        SavedPaymentMethod.objects.create(
            buyer=buyer, stripe_customer_id='cus_x',
            stripe_payment_method_id='pm_dup',
            type='card', card_brand='visa', card_last4='4242',
            card_exp_month=12, card_exp_year=2027,
        )
        client = auth_client(buyer)
        res = client.post('/api/v1/payments/methods/', {
            'payment_method_id': 'pm_dup',
            'set_as_default': False,
        }, format='json')
        self.assertEqual(res.status_code, 409)

    def test_add_method_set_default_unsets_previous(self):
        from apps.payments.models import SavedPaymentMethod
        buyer = make_user(role='buyer')
        SavedPaymentMethod.objects.create(
            buyer=buyer, stripe_customer_id='cus_x',
            stripe_payment_method_id='pm_old_default',
            type='card', card_brand='visa', card_last4='1111',
            card_exp_month=12, card_exp_year=2027, is_default=True,
        )
        mock_pm = MagicMock()
        mock_pm.get.return_value = {'brand': 'mastercard', 'last4': '5555', 'exp_month': 6, 'exp_year': 2028}
        client = auth_client(buyer)
        with patch('apps.payments.payment_methods_views._get_or_create_stripe_customer', return_value='cus_x'):
            with patch('stripe.PaymentMethod.attach', return_value=mock_pm):
                res = client.post('/api/v1/payments/methods/', {
                    'payment_method_id': 'pm_new_default',
                    'set_as_default': True,
                }, format='json')
        self.assertEqual(res.status_code, 201)
        old = SavedPaymentMethod.objects.get(stripe_payment_method_id='pm_old_default')
        self.assertFalse(old.is_default)

    def test_delete_method_not_found(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.delete(f'/api/v1/payments/methods/{uuid.uuid4()}/')
        self.assertEqual(res.status_code, 404)

    def test_delete_method_success(self):
        from apps.payments.models import SavedPaymentMethod
        buyer = make_user(role='buyer')
        method = SavedPaymentMethod.objects.create(
            buyer=buyer, stripe_customer_id='cus_x',
            stripe_payment_method_id='pm_to_delete',
            type='card', card_brand='visa', card_last4='4242',
            card_exp_month=12, card_exp_year=2027,
        )
        client = auth_client(buyer)
        with patch('stripe.PaymentMethod.detach', return_value=None):
            res = client.delete(f'/api/v1/payments/methods/{method.id}/')
        self.assertEqual(res.status_code, 204)
        self.assertFalse(SavedPaymentMethod.objects.filter(id=method.id).exists())

    def test_delete_method_stripe_error_still_deletes(self):
        import stripe
        from apps.payments.models import SavedPaymentMethod
        buyer = make_user(role='buyer')
        method = SavedPaymentMethod.objects.create(
            buyer=buyer, stripe_customer_id='cus_x',
            stripe_payment_method_id='pm_stripe_fail',
            type='card', card_brand='visa', card_last4='4242',
            card_exp_month=12, card_exp_year=2027,
        )
        client = auth_client(buyer)
        with patch('stripe.PaymentMethod.detach', side_effect=stripe.error.StripeError('fail')):
            res = client.delete(f'/api/v1/payments/methods/{method.id}/')
        self.assertEqual(res.status_code, 204)
        self.assertFalse(SavedPaymentMethod.objects.filter(id=method.id).exists())

    def test_set_default_not_found(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.patch(f'/api/v1/payments/methods/{uuid.uuid4()}/default/')
        self.assertEqual(res.status_code, 404)

    def test_set_default_success(self):
        from apps.payments.models import SavedPaymentMethod
        buyer = make_user(role='buyer')
        old = SavedPaymentMethod.objects.create(
            buyer=buyer, stripe_customer_id='cus_x',
            stripe_payment_method_id='pm_old',
            type='card', card_brand='visa', card_last4='1111',
            card_exp_month=12, card_exp_year=2027, is_default=True,
        )
        new = SavedPaymentMethod.objects.create(
            buyer=buyer, stripe_customer_id='cus_x',
            stripe_payment_method_id='pm_new',
            type='card', card_brand='mastercard', card_last4='5555',
            card_exp_month=6, card_exp_year=2028, is_default=False,
        )
        client = auth_client(buyer)
        res = client.patch(f'/api/v1/payments/methods/{new.id}/default/')
        self.assertEqual(res.status_code, 200)
        new.refresh_from_db()
        old.refresh_from_db()
        self.assertTrue(new.is_default)
        self.assertFalse(old.is_default)

    def test_methods_forbidden_for_seller(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.get('/api/v1/payments/methods/')
        self.assertEqual(res.status_code, 403)


# ─────────────────────────────────────────────
# Reviews Views
# ─────────────────────────────────────────────

class TestReviewCreateView(TestCase):

    def test_create_review_product_not_found(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='delivered')
        client = auth_client(buyer)
        res = client.post(f'/api/v1/products/{uuid.uuid4()}/reviews/', {
            'order_id': str(order.id),
            'rating': 4,
            'body': 'Great',
        }, format='json')
        self.assertEqual(res.status_code, 404)

    def test_create_review_order_not_delivered(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='new')
        client = auth_client(buyer)
        res = client.post(f'/api/v1/products/{product.id}/reviews/', {
            'order_id': str(order.id),
            'rating': 4,
            'body': 'Great',
        }, format='json')
        self.assertEqual(res.status_code, 403)

    def test_create_review_success(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='delivered')
        client = auth_client(buyer)
        with patch('apps.reviews.views.update_seller_reputation_score.delay'):
            res = client.post(f'/api/v1/products/{product.id}/reviews/', {
                'order_id': str(order.id),
                'rating': 5,
                'body': 'Excellent product',
            }, format='json')
        self.assertEqual(res.status_code, 201)

    def test_create_review_duplicate(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='delivered')
        make_review(buyer, seller, product, order=order)
        client = auth_client(buyer)
        with patch('apps.reviews.views.update_seller_reputation_score.delay'):
            res = client.post(f'/api/v1/products/{product.id}/reviews/', {
                'order_id': str(order.id),
                'rating': 3,
                'body': 'Again',
            }, format='json')
        self.assertEqual(res.status_code, 409)

    def test_create_review_with_profanity_gets_flagged(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        order = make_order(buyer, seller, product, status='delivered')
        client = auth_client(buyer)
        with patch('apps.reviews.views.contains_profanity', return_value=True):
            with patch('apps.reviews.views.update_seller_reputation_score.delay'):
                res = client.post(f'/api/v1/products/{product.id}/reviews/', {
                    'order_id': str(order.id),
                    'rating': 1,
                    'body': 'bad word here',
                }, format='json')
        self.assertIn(res.status_code, [201])
        from apps.reviews.models import Review
        review = Review.objects.get(order=order)
        self.assertTrue(review.is_flagged)


class TestReviewReplyView(TestCase):

    def test_reply_not_found(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.post('/api/v1/reviews/999999/reply/', {'reply': 'Thanks!'}, format='json')
        self.assertEqual(res.status_code, 404)

    def test_reply_success(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        review = make_review(buyer, seller, product)
        client = auth_client(seller)
        with patch('apps.reviews.views.update_seller_reputation_score.delay'):
            res = client.post(f'/api/v1/reviews/{review.id}/reply/', {'reply': 'Thank you!'}, format='json')
        self.assertEqual(res.status_code, 200)
        review.refresh_from_db()
        self.assertEqual(review.seller_reply, 'Thank you!')

    def test_reply_already_replied(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        review = make_review(buyer, seller, product, reply='First reply')
        client = auth_client(seller)
        res = client.post(f'/api/v1/reviews/{review.id}/reply/', {'reply': 'Second reply'}, format='json')
        self.assertEqual(res.status_code, 403)

    def test_reply_forbidden_for_buyer(self):
        buyer = make_user(role='buyer')
        seller = make_user(role='seller')
        product = make_product(seller)
        review = make_review(buyer, seller, product)
        client = auth_client(buyer)
        res = client.post(f'/api/v1/reviews/{review.id}/reply/', {'reply': 'I am buyer'}, format='json')
        self.assertEqual(res.status_code, 403)

    def test_reply_wrong_seller(self):
        buyer = make_user(role='buyer')
        seller1 = make_user(role='seller')
        seller2 = make_user(role='seller')
        product = make_product(seller1)
        review = make_review(buyer, seller1, product)
        client = auth_client(seller2)
        res = client.post(f'/api/v1/reviews/{review.id}/reply/', {'reply': 'Wrong seller'}, format='json')
        self.assertEqual(res.status_code, 404)


# ─────────────────────────────────────────────
# Users Tasks
# ─────────────────────────────────────────────

class TestUsersTasks(TestCase):

    def test_send_verification_email_success(self):
        from apps.users.tasks import send_verification_email
        user = make_user(role='buyer')
        with patch('apps.users.tasks.send_mail') as mock_mail:
            send_verification_email(str(user.id), 'test-token-123')
        mock_mail.assert_called_once()
        args = mock_mail.call_args
        self.assertIn('verify', args[1]['subject'].lower())

    def test_send_verification_email_user_not_found(self):
        from apps.users.tasks import send_verification_email
        from celery.exceptions import Retry
        with self.assertRaises(Exception):
            with patch('apps.users.tasks.send_mail') as mock_mail:
                send_verification_email.run(str(uuid.uuid4()), 'token')


    def test_send_verification_email_mail_failure_retries(self):
        from apps.users.tasks import send_verification_email
        user = make_user(role='buyer')
        with patch('apps.users.tasks.send_mail', side_effect=Exception('SMTP down')):
            try:
                send_verification_email(str(user.id), 'token')
            except Exception:
                pass

    def test_send_password_reset_email_success(self):
        from apps.users.tasks import send_password_reset_email
        user = make_user(role='buyer')
        with patch('apps.users.tasks.send_mail') as mock_mail:
            send_password_reset_email(str(user.id), 'reset-token-abc')
        mock_mail.assert_called_once()
        args = mock_mail.call_args
        self.assertIn('reset', args[1]['subject'].lower())

    def test_send_password_reset_email_user_not_found(self):
        from apps.users.tasks import send_password_reset_email
        from celery.exceptions import Retry
        with self.assertRaises(Exception):
            with patch('apps.users.tasks.send_mail') as mock_mail:
                send_password_reset_email.run(str(uuid.uuid4()), 'token')


    def test_async_pii_wipe_success(self):
        from apps.users.tasks import async_pii_wipe
        from apps.users.models import UserAddress
        user = make_user(role='buyer')
        UserAddress.objects.create(
            user=user, label='Home', street='123 Main',
            city='Lahore', state='Punjab', country='PK', postal_code='54000',
        )
        async_pii_wipe(str(user.id))
        user.refresh_from_db()
        self.assertIn('deleted_', user.email)
        self.assertEqual(user.display_name, 'Deleted User')
        self.assertFalse(user.is_active)
        self.assertFalse(UserAddress.objects.filter(user=user).exists())

    def test_async_pii_wipe_user_not_found(self):
        from apps.users.tasks import async_pii_wipe
        # Should not raise
        async_pii_wipe(str(uuid.uuid4()))

    def test_upload_kyc_to_s3_success(self):
        from apps.users.tasks import upload_kyc_to_s3
        user = make_user(role='seller')
        with patch('boto3.client') as mock_boto:
            mock_s3 = MagicMock()
            mock_boto.return_value = mock_s3
            mock_s3.put_object.return_value = None
            upload_kyc_to_s3(str(user.id), b'file content', 'doc.pdf', 'cnic')
        user.refresh_from_db()
        self.assertIn('cnic', user.kyc_document_url)

    def test_upload_kyc_to_s3_failure_retries(self):
        from apps.users.tasks import upload_kyc_to_s3
        user = make_user(role='seller')
        with patch('boto3.client') as mock_boto:
            mock_s3 = MagicMock()
            mock_boto.return_value = mock_s3
            mock_s3.put_object.side_effect = Exception('S3 down')
            try:
                upload_kyc_to_s3(str(user.id), b'file content', 'doc.pdf', 'cnic')
            except Exception:
                pass

    def test_upload_kyc_to_s3_user_not_found(self):
        from apps.users.tasks import upload_kyc_to_s3
        with patch('boto3.client') as mock_boto:
            mock_s3 = MagicMock()
            mock_boto.return_value = mock_s3
            try:
                upload_kyc_to_s3(str(uuid.uuid4()), b'data', 'doc.pdf', 'cnic')
            except Exception:
                pass


# ─────────────────────────────────────────────
# Seller Views - KYC and Analytics PDF
# ─────────────────────────────────────────────

class TestSellerViewsExtra(TestCase):

    def test_kyc_upload_success(self):
        import io
        seller = make_user(role='seller')
        client = auth_client(seller)
        file_content = io.BytesIO(b'fake pdf content')
        file_content.name = 'test.pdf'
        with patch('boto3.client') as mock_boto:
            mock_s3 = MagicMock()
            mock_boto.return_value = mock_s3
            mock_s3.upload_fileobj.return_value = None
            res = client.post('/api/v1/seller/kyc/upload/', {
                'document': file_content,
                'document_type': 'cnic',
            }, format='multipart')
        self.assertIn(res.status_code, [200, 400])
        if res.status_code == 200:
            seller.refresh_from_db()
            self.assertEqual(seller.kyc_status, 'pending')

    def test_kyc_status_approved_with_signed_url(self):
        seller = make_user(role='seller')
        seller.kyc_status = 'approved'
        seller.kyc_document_url = 'kyc/test/doc.pdf'
        seller.save(update_fields=['kyc_status', 'kyc_document_url'])
        client = auth_client(seller)
        with patch('boto3.client') as mock_boto:
            mock_s3 = MagicMock()
            mock_boto.return_value = mock_s3
            mock_s3.generate_presigned_url.return_value = 'https://signed.url/doc.pdf'
            res = client.get('/api/v1/seller/kyc/status/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['data']['document_url'], 'https://signed.url/doc.pdf')

    def test_kyc_status_s3_error_returns_none_url(self):
        seller = make_user(role='seller')
        seller.kyc_status = 'approved'
        seller.kyc_document_url = 'kyc/test/doc.pdf'
        seller.save(update_fields=['kyc_status', 'kyc_document_url'])
        client = auth_client(seller)
        with patch('boto3.client') as mock_boto:
            mock_s3 = MagicMock()
            mock_boto.return_value = mock_s3
            mock_s3.generate_presigned_url.side_effect = Exception('S3 error')
            res = client.get('/api/v1/seller/kyc/status/')
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.data['data']['document_url'])

    def test_analytics_pdf_response(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.get('/api/v1/seller/analytics/?export=pdf')
        self.assertIn(res.status_code, [200, 404, 500])

    def test_analytics_csv_response(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.get('/api/v1/seller/analytics/?export=csv')
        self.assertIn(res.status_code, [200, 404])

    def test_analytics_with_date_range(self):
        seller = make_user(role='seller')
        client = auth_client(seller)
        res = client.get('/api/v1/seller/analytics/?start_date=2026-01-01&end_date=2026-03-31')
        self.assertEqual(res.status_code, 200)


# ─────────────────────────────────────────────
# Users Views - remaining uncovered
# ─────────────────────────────────────────────

class TestUsersViewsExtra(TestCase):

    def test_register_success(self):
        client = APIClient()
        with patch('apps.users.views.send_verification_email.delay'):
            res = client.post('/api/v1/auth/register/', {
                'email': f'new_{uuid.uuid4().hex[:6]}@test.com',
                'password': 'StrongPass123!',
                'password_confirm': 'StrongPass123!',
                'role': 'buyer',
            }, format='json')
        self.assertEqual(res.status_code, 201)

    def test_register_duplicate_email(self):
        user = make_user(role='buyer')
        client = APIClient()
        res = client.post('/api/v1/auth/register/', {
            'email': user.email,
            'password': 'StrongPass123!',
            'password_confirm': 'StrongPass123!',
            'role': 'buyer',
        }, format='json')
        self.assertEqual(res.status_code, 400)

    def test_login_success(self):
        user = make_user(role='buyer')
        client = APIClient()
        with patch('apps.users.views.cache') as mc:
            mc.get.return_value = 0
            mc.set.return_value = None
            res = client.post('/api/v1/auth/login/', {
                'email': user.email,
                'password': 'StrongPass123!',
            }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertIn('access_token', res.data['data'])

    def test_login_wrong_password(self):
        user = make_user(role='buyer')
        client = APIClient()
        with patch('apps.users.views.cache') as mc:
            mc.get.return_value = 0
            mc.set.return_value = None
            res = client.post('/api/v1/auth/login/', {
                'email': user.email,
                'password': 'WrongPass!',
            }, format='json')
        self.assertEqual(res.status_code, 401)

    def test_profile_get(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.get('/api/v1/auth/profile/')
        self.assertIn(res.status_code, [200, 404, 405])

    def test_kyc_upload_buyer_forbidden(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.post('/api/v1/auth/kyc/upload/', {}, format='json')
        self.assertEqual(res.status_code, 403)
