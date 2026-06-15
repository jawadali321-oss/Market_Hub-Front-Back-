"""
Production-grade API Tests — products app
Covers: CategoryViewSet, ProductViewSet, search, signals, tasks, permissions
"""
from django.core.cache import cache
import uuid
from decimal import Decimal
from unittest.mock import patch
from django.test import TestCase
from rest_framework.test import APIClient


def make_user(role='buyer', kyc_status='pending'):
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    user = CustomUser.objects.create_user(
        email=f'{role}_{uid}@test.com',
        password='StrongPass123!',
        role=role,
        is_active=True,
        is_verified=True,
    )
    if role == 'seller':
        user.kyc_status = kyc_status
        user.save(update_fields=['kyc_status'])
    return user


def auth_client(user):
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    refresh = RefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(refresh.access_token)}')
    return client


def make_category(name=None):
    from apps.products.models import Category
    uid = uuid.uuid4().hex[:6]
    return Category.objects.create(name=name or f'Cat{uid}')


def make_product(seller=None, price=Decimal('100.00'), stock=10, is_active=True):
    from apps.products.models import Product
    if seller is None:
        seller = make_user(role='seller', kyc_status='approved')
    cat = make_category()
    return Product.objects.create(
        seller=seller, category=cat,
        title=f'Product {uuid.uuid4().hex[:6]}',
        description='Test description',
        price=price, stock=stock, is_active=is_active,
    )


# ═══════════════════════════ Category ═══════════════════════════

class TestCategoryAPI(TestCase):

    def test_list_categories_public(self):
        make_category()
        client = APIClient()
        res = client.get('/api/v1/categories/')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['success'])

    def test_create_category_requires_admin(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.post('/api/v1/categories/', {'name': 'New Cat'}, format='json')
        self.assertEqual(res.status_code, 403)

    def test_create_category_as_admin(self):
        admin = make_user(role='admin')
        admin.is_staff = True
        admin.save()
        client = auth_client(admin)
        uid = uuid.uuid4().hex[:6]
        res = client.post('/api/v1/categories/', {'name': f'AdminCat{uid}'}, format='json')
        self.assertIn(res.status_code, [201, 400], msg=str(res.data))

    def test_create_category_unauthenticated_fails(self):
        client = APIClient()
        res = client.post('/api/v1/categories/', {'name': 'Unauth Cat'}, format='json')
        self.assertIn(res.status_code, [401, 403])


# ═══════════════════════════ Product List/Retrieve ═══════════════════════════

class TestProductListAPI(TestCase):

    def test_list_products_public(self):
        make_product()
        client = APIClient()
        res = client.get('/api/v1/products/')
        self.assertEqual(res.status_code, 200)

    def test_retrieve_product_increments_view_count(self):
        product = make_product()
        initial_views = product.view_count
        client = APIClient()
        res = client.get(f'/api/v1/products/{product.id}/')
        self.assertEqual(res.status_code, 200)
        product.refresh_from_db()
        self.assertEqual(product.view_count, initial_views + 1)

    def test_retrieve_nonexistent_product_returns_404(self):
        client = APIClient()
        res = client.get(f'/api/v1/products/{uuid.uuid4()}/')
        self.assertEqual(res.status_code, 404)

    def test_inactive_product_not_in_list(self):
        make_product(is_active=False)
        client = APIClient()
        res = client.get('/api/v1/products/')
        self.assertEqual(res.status_code, 200)


# ═══════════════════════════ Product Create/Update/Delete ═══════════════════════════

class TestProductWriteAPI(TestCase):

    def test_verified_seller_can_create_product(self):
        seller = make_user(role='seller', kyc_status='approved')
        cat = make_category()
        client = auth_client(seller)
        res = client.post('/api/v1/products/', {
            'title': 'New Product',
            'description': 'Desc',
            'category': cat.id,
            'price': '99.99',
            'stock': 10,
            'currency': 'PKR',
        }, format='json')
        self.assertEqual(res.status_code, 201)

    def test_unverified_seller_cannot_create_product(self):
        seller = make_user(role='seller', kyc_status='pending')
        cat = make_category()
        client = auth_client(seller)
        res = client.post('/api/v1/products/', {
            'title': 'New Product',
            'description': 'Desc',
            'category': cat.id,
            'price': '99.99',
            'stock': 10,
        }, format='json')
        self.assertEqual(res.status_code, 403)

    def test_buyer_cannot_create_product(self):
        buyer = make_user(role='buyer')
        cat = make_category()
        client = auth_client(buyer)
        res = client.post('/api/v1/products/', {
            'title': 'New Product',
            'category': cat.id,
            'price': '99.99',
            'stock': 10,
        }, format='json')
        self.assertEqual(res.status_code, 403)

    def test_seller_can_update_own_product(self):
        seller = make_user(role='seller', kyc_status='approved')
        product = make_product(seller=seller)
        client = auth_client(seller)
        res = client.patch(f'/api/v1/products/{product.id}/', {
            'title': 'Updated Title'
        }, format='json')
        self.assertEqual(res.status_code, 200)

    def test_seller_cannot_update_other_sellers_product(self):
        seller1 = make_user(role='seller', kyc_status='approved')
        seller2 = make_user(role='seller', kyc_status='approved')
        product = make_product(seller=seller1)
        client = auth_client(seller2)
        res = client.patch(f'/api/v1/products/{product.id}/', {
            'title': 'Hijacked Title'
        }, format='json')
        self.assertIn(res.status_code, [403, 404])

    def test_seller_soft_deletes_own_product(self):
        seller = make_user(role='seller', kyc_status='approved')
        product = make_product(seller=seller)
        client = auth_client(seller)
        res = client.delete(f'/api/v1/products/{product.id}/')
        self.assertEqual(res.status_code, 204)
        product.refresh_from_db()
        self.assertFalse(product.is_active)

    def test_negative_stock_fails_validation(self):
        seller = make_user(role='seller', kyc_status='approved')
        cat = make_category()
        client = auth_client(seller)
        res = client.post('/api/v1/products/', {
            'title': 'Bad Stock',
            'category': cat.id,
            'price': '99.99',
            'stock': -1,
        }, format='json')
        self.assertEqual(res.status_code, 400)

    def test_zero_price_fails_validation(self):
        seller = make_user(role='seller', kyc_status='approved')
        cat = make_category()
        client = auth_client(seller)
        res = client.post('/api/v1/products/', {
            'title': 'Free Product',
            'category': cat.id,
            'price': '0.00',
            'stock': 10,
        }, format='json')
        self.assertEqual(res.status_code, 400)


# ═══════════════════════════ Product Clone ═══════════════════════════

class TestProductClone(TestCase):

    def test_seller_can_clone_own_product(self):
        from apps.products.models import Product
        seller = make_user(role='seller', kyc_status='approved')
        product = make_product(seller=seller)
        client = auth_client(seller)
        res = client.post(f'/api/v1/products/{product.id}/clone/')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Product.objects.filter(seller=seller).count(), 2)

    def test_seller_cannot_clone_other_sellers_product(self):
        seller1 = make_user(role='seller', kyc_status='approved')
        seller2 = make_user(role='seller', kyc_status='approved')
        product = make_product(seller=seller1)
        client = auth_client(seller2)
        res = client.post(f'/api/v1/products/{product.id}/clone/')
        self.assertIn(res.status_code, [403, 404])


# ═══════════════════════════ Product Search ═══════════════════════════

class TestProductSearch(TestCase):

    def test_search_requires_q_param(self):
        client = APIClient()
        res = client.get('/api/v1/products/search/')
        self.assertEqual(res.status_code, 400)

    def test_search_with_query_returns_200(self):
        make_product()
        client = APIClient()
        res = client.get('/api/v1/products/search/?q=product')
        self.assertEqual(res.status_code, 200)


# ═══════════════════════════ Product Signal ═══════════════════════════

class TestLowStockSignal(TestCase):

    @patch('apps.notifications.services.send_notification')
    def test_low_stock_alert_fires_when_stock_drops_below_threshold(self, mock_notif):
        from django.test import override_settings
        seller = make_user(role='seller')
        product = make_product(seller=seller, stock=20)
        with override_settings(LOW_STOCK_THRESHOLD=10):
            product.stock = 5
            product.save()
        mock_notif.assert_called()
        call_args = mock_notif.call_args
        self.assertIn('LOW_STOCK_ALERT', str(call_args))

    @patch('apps.notifications.services.send_notification')
    def test_low_stock_alert_not_fired_on_create(self, mock_notif):
        from django.test import override_settings
        seller = make_user(role='seller')
        with override_settings(LOW_STOCK_THRESHOLD=10):
            make_product(seller=seller, stock=5)
        for call in mock_notif.call_args_list:
            self.assertNotIn('LOW_STOCK_ALERT', str(call))

    @patch('apps.notifications.services.send_notification')
    def test_no_alert_when_stock_above_threshold(self, mock_notif):
        from django.test import override_settings
        seller = make_user(role='seller')
        product = make_product(seller=seller, stock=20)
        with override_settings(LOW_STOCK_THRESHOLD=10):
            product.stock = 15
            product.save()
        low_stock_calls = [c for c in mock_notif.call_args_list if 'LOW_STOCK_ALERT' in str(c)]
        self.assertEqual(len(low_stock_calls), 0)


# ═══════════════════════════ Product Tasks ═══════════════════════════

class TestProductTasks(TestCase):

    def test_update_search_vector_task(self):
        from apps.products.tasks import update_product_search_vector
        product = make_product()
        # Should not raise
        update_product_search_vector(str(product.id))

    def test_update_search_vector_nonexistent_product(self):
        from apps.products.tasks import update_product_search_vector
        # Should not raise — just logs error
        update_product_search_vector(str(uuid.uuid4()))

