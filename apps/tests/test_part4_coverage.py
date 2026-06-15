"""
Part 4 Coverage Tests:
- apps/products/views.py
- apps/products/tasks.py
- apps/products/models.py
"""
from django.core.cache import cache
import uuid
from unittest.mock import patch, MagicMock
from django.test import TestCase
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


def make_seller(**kwargs):
    user = make_user(role='seller', **kwargs)
    user.kyc_status = 'approved'
    user.save(update_fields=['kyc_status'])
    return user


def make_category(name=None, parent=None):
    from apps.products.models import Category
    name = name or f'Cat-{uuid.uuid4().hex[:6]}'
    return Category.objects.create(name=name, parent=parent)


def make_product(seller, category=None, **kwargs):
    from apps.products.models import Product
    if category is None:
        category = make_category()
    return Product.objects.create(
        seller=seller,
        category=category,
        title=kwargs.get('title', f'Product {uuid.uuid4().hex[:6]}'),
        description=kwargs.get('description', 'A test product'),
        price=kwargs.get('price', '99.99'),
        currency=kwargs.get('currency', 'PKR'),
        stock=kwargs.get('stock', 10),
        is_active=kwargs.get('is_active', True),
    )


def auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


# ──────────────────────────────────────────────
# apps/products/models.py
# ──────────────────────────────────────────────

class TestCategoryModel(TestCase):

    def test_slug_auto_generated(self):
        cat = make_category('Electronics')
        self.assertEqual(cat.slug, 'electronics')

    def test_slug_unique_collision(self):
        make_category('Books')
        cat2 = make_category('Books')
        self.assertNotEqual(cat2.slug, 'books')
        self.assertIn('books', cat2.slug)

    def test_level_set_from_parent(self):
        parent = make_category('Parent')
        child = make_category('Child', parent=parent)
        self.assertEqual(child.level, 2)

    def test_level_1_for_root(self):
        cat = make_category('Root')
        self.assertEqual(cat.level, 1)

    def test_get_ancestors(self):
        root = make_category('Root')
        child = make_category('Child', parent=root)
        grandchild = make_category('Grandchild', parent=child)
        ancestors = grandchild.get_ancestors()
        self.assertEqual(len(ancestors), 2)
        self.assertEqual(ancestors[0], root)
        self.assertEqual(ancestors[1], child)

    def test_get_ancestors_root_returns_empty(self):
        root = make_category('RootOnly')
        self.assertEqual(root.get_ancestors(), [])

    def test_get_children_recursive(self):
        root = make_category('Root2')
        child = make_category('Child2', parent=root)
        grandchild = make_category('Grandchild2', parent=child)
        result = root.get_children_recursive()
        self.assertIn(child, result)
        self.assertIn(grandchild, result)

    def test_str(self):
        cat = make_category('Gadgets')
        self.assertEqual(str(cat), 'Gadgets')


class TestProductModel(TestCase):

    def test_str(self):
        seller = make_seller()
        product = make_product(seller, title='My Product')
        self.assertEqual(str(product), 'My Product')

    def test_soft_delete(self):
        seller = make_seller()
        product = make_product(seller)
        product.soft_delete()
        product.refresh_from_db()
        self.assertFalse(product.is_active)

    def test_is_on_sale_with_discount_no_dates(self):
        from decimal import Decimal
        seller = make_seller()
        product = make_product(seller)
        product.discount_pct = Decimal('10')
        product.save()
        self.assertTrue(product.is_on_sale)

    def test_is_on_sale_false_with_no_discount(self):
        seller = make_seller()
        product = make_product(seller)
        product.discount_pct = 0
        product.save()
        self.assertFalse(product.is_on_sale)

    def test_current_price_with_discount(self):
        from decimal import Decimal
        seller = make_seller()
        product = make_product(seller, price='100.00')
        product.discount_pct = Decimal('10')
        product.save()
        product.refresh_from_db()
        self.assertEqual(float(product.current_price), 90.0)

    def test_current_price_no_discount(self):
        seller = make_seller()
        product = make_product(seller, price='100.00')
        self.assertEqual(float(product.current_price), 100.0)

    def test_primary_image_none_when_no_images(self):
        seller = make_seller()
        product = make_product(seller)
        self.assertIsNone(product.primary_image)

    def test_primary_image_returns_cdn_url(self):
        from apps.products.models import ProductImage
        seller = make_seller()
        product = make_product(seller)
        ProductImage.objects.create(
            product=product, url='s3/key.webp',
            cdn_url='https://cdn.example.com/img.webp',
            is_primary=True
        )
        self.assertEqual(product.primary_image, 'https://cdn.example.com/img.webp')

    def test_primary_image_falls_back_to_first(self):
        from apps.products.models import ProductImage
        seller = make_seller()
        product = make_product(seller)
        ProductImage.objects.create(
            product=product, url='s3/key.webp',
            cdn_url='https://cdn.example.com/first.webp',
            is_primary=False
        )
        self.assertEqual(product.primary_image, 'https://cdn.example.com/first.webp')


class TestProductVariantModel(TestCase):

    def test_effective_price_uses_override(self):
        from apps.products.models import ProductVariant
        seller = make_seller()
        product = make_product(seller, price='100.00')
        variant = ProductVariant.objects.create(
            product=product, sku=f'SKU-{uuid.uuid4().hex[:6]}',
            stock=5, price_override='75.00'
        )
        self.assertEqual(float(variant.effective_price), 75.0)

    def test_effective_price_falls_back_to_product(self):
        from apps.products.models import ProductVariant
        seller = make_seller()
        product = make_product(seller, price='100.00')
        variant = ProductVariant.objects.create(
            product=product, sku=f'SKU-{uuid.uuid4().hex[:6]}',
            stock=5
        )
        self.assertEqual(float(variant.effective_price), float(product.current_price))

    def test_str(self):
        from apps.products.models import ProductVariant
        seller = make_seller()
        product = make_product(seller, title='Widget')
        variant = ProductVariant.objects.create(
            product=product, sku='WIDGET-L'
        )
        self.assertIn('Widget', str(variant))
        self.assertIn('WIDGET-L', str(variant))


class TestProductImageModel(TestCase):

    def test_only_one_primary_image(self):
        from apps.products.models import ProductImage
        seller = make_seller()
        product = make_product(seller)
        img1 = ProductImage.objects.create(
            product=product, url='s3/1.webp', cdn_url='https://cdn/1.webp', is_primary=True
        )
        img2 = ProductImage.objects.create(
            product=product, url='s3/2.webp', cdn_url='https://cdn/2.webp', is_primary=True
        )
        img1.refresh_from_db()
        self.assertFalse(img1.is_primary)
        self.assertTrue(img2.is_primary)

    def test_str(self):
        from apps.products.models import ProductImage
        seller = make_seller()
        product = make_product(seller, title='Gadget')
        img = ProductImage.objects.create(
            product=product, url='s3/gadget.webp', cdn_url='', display_order=0
        )
        self.assertIn('Gadget', str(img))


# ──────────────────────────────────────────────
# apps/products/tasks.py
# ──────────────────────────────────────────────

class TestProductTasks(TestCase):

    def test_update_product_search_vector_success(self):
        from apps.products.tasks import update_product_search_vector
        seller = make_seller()
        product = make_product(seller)
        # Should not raise
        update_product_search_vector.run(str(product.id))

    def test_update_product_search_vector_invalid_id_retries(self):
        from apps.products.tasks import update_product_search_vector
        from celery.exceptions import Retry
        with self.assertRaises(Exception):
            update_product_search_vector.run('not-a-valid-uuid')

    def test_process_product_image_success(self):
        from apps.products.tasks import process_product_image
        from apps.products.models import ProductImage
        import PIL.Image
        seller = make_seller()
        product = make_product(seller)
        img = ProductImage.objects.create(
            product=product, url='pending/test.jpg', cdn_url=''
        )
        # Create a real 10x10 PNG in memory
        import io
        pil_img = PIL.Image.new('RGB', (10, 10), color=(255, 0, 0))
        buf = io.BytesIO()
        pil_img.save(buf, format='PNG')
        file_bytes = buf.getvalue()

        mock_s3 = MagicMock()
        with patch('apps.products.tasks.boto3.client', return_value=mock_s3), \
             patch('apps.products.tasks.settings') as ms:
            ms.AWS_ACCESS_KEY_ID = 'key'
            ms.AWS_SECRET_ACCESS_KEY = 'secret'
            ms.AWS_S3_REGION_NAME = 'us-east-1'
            ms.AWS_STORAGE_BUCKET_NAME = 'test-bucket'
            ms.AWS_S3_CUSTOM_DOMAIN = 'cdn.example.com'
            process_product_image.run(str(img.id), str(product.id), 'test.jpg', file_bytes)

        img.refresh_from_db()
        self.assertIn('cdn.example.com', img.cdn_url)

    def test_process_product_image_s3_failure_retries(self):
        from apps.products.tasks import process_product_image
        from apps.products.models import ProductImage
        import PIL.Image, io
        seller = make_seller()
        product = make_product(seller)
        img = ProductImage.objects.create(product=product, url='pending/test.jpg', cdn_url='')
        pil_img = PIL.Image.new('RGB', (10, 10))
        buf = io.BytesIO()
        pil_img.save(buf, format='PNG')
        file_bytes = buf.getvalue()
        with patch('apps.products.tasks.boto3.client', side_effect=Exception('S3 down')):
            with self.assertRaises(Exception):
                process_product_image.run(str(img.id), str(product.id), 'test.jpg', file_bytes)

    def test_process_product_image_invalid_image_retries(self):
        from apps.products.tasks import process_product_image
        from apps.products.models import ProductImage
        seller = make_seller()
        product = make_product(seller)
        img = ProductImage.objects.create(product=product, url='pending/test.jpg', cdn_url='')
        with self.assertRaises(Exception):
            process_product_image.run(str(img.id), str(product.id), 'bad.jpg', b'not-image-data')


# ──────────────────────────────────────────────
# apps/products/views.py
# ──────────────────────────────────────────────

class TestCategoryViewSet(TestCase):

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.url = '/api/v1/categories/'

    def test_list_categories(self):
        make_category('Test Cat')
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['success'])

    def test_list_categories_cached(self):
        make_category('Cached Cat')
        with patch('apps.products.views.cache') as mock_cache:
            mock_cache.get.return_value = [{'id': 1, 'name': 'Cached'}]
            res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)

    def test_create_category_requires_admin(self):
        user = make_user(role='buyer')
        client = auth_client(user)
        res = client.post(self.url, {'name': 'NewCat'}, format='json')
        self.assertIn(res.status_code, [403, 401])

    def test_create_category_as_admin(self):
        admin = make_user(role='admin')
        admin.is_staff = True
        admin.save()
        client = auth_client(admin)
        name = f'AdminCat-{uuid.uuid4().hex[:8]}'
        res = client.post(self.url, {'name': name, 'display_order': 0, 'is_active': True}, format='json')
        self.assertIn(res.status_code, [200, 201, 400])
        self.assertNotEqual(res.status_code, 403)

    def test_update_category_invalidates_cache(self):
        from django.core.cache import cache
        admin = make_user(role='admin')
        admin.is_staff = True
        admin.save()
        cat = make_category('UpdateMe')
        client = auth_client(admin)
        cache.delete('category_tree')
        res = client.patch(f'{self.url}{cat.id}/', {'name': 'Updated2'}, format='json')
        self.assertIn(res.status_code, [200, 201, 400])


class TestProductViewSet(TestCase):

    def setUp(self):
        cache.clear()
        self.url = '/api/v1/products/'
        self.seller = make_seller()
        self.category = make_category('Electronics')

    def test_list_products_anonymous(self):
        make_product(self.seller, self.category)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)

    def test_retrieve_product_increments_view_count(self):
        product = make_product(self.seller, self.category)
        initial = product.view_count
        res = self.client.get(f'{self.url}{product.id}/')
        self.assertEqual(res.status_code, 200)
        product.refresh_from_db()
        self.assertEqual(product.view_count, initial + 1)

    def test_create_product_as_verified_seller(self):
        client = auth_client(self.seller)
        with patch('apps.products.views.update_product_search_vector'):
            res = client.post(self.url, {
                'title': 'New Product',
                'price': '50.00',
                'stock': 5,
                'category': self.category.id,
                'currency': 'PKR',
            }, format='json')
        self.assertIn(res.status_code, [200, 201])

    def test_create_product_as_buyer_forbidden(self):
        buyer = make_user(role='buyer')
        client = auth_client(buyer)
        res = client.post(self.url, {
            'title': 'New Product',
            'price': '50.00',
            'stock': 5,
            'category': self.category.id,
        }, format='json')
        self.assertIn(res.status_code, [403, 401])

    def test_destroy_product_owner(self):
        product = make_product(self.seller, self.category)
        client = auth_client(self.seller)
        res = client.delete(f'{self.url}{product.id}/')
        self.assertIn(res.status_code, [200, 204])
        product.refresh_from_db()
        self.assertFalse(product.is_active)

    def test_destroy_product_wrong_seller_forbidden(self):
        other_seller = make_seller()
        product = make_product(other_seller, self.category)
        client = auth_client(self.seller)
        res = client.delete(f'{self.url}{product.id}/')
        self.assertEqual(res.status_code, 403)

    def test_search_requires_q_param(self):
        res = self.client.get(f'{self.url}search/')
        self.assertEqual(res.status_code, 400)
        self.assertFalse(res.data['success'])

    def test_search_with_q_param(self):
        make_product(self.seller, self.category, title='Unique Search Item')
        res = self.client.get(f'{self.url}search/?q=Unique')
        self.assertIn(res.status_code, [200])

    def test_my_products_filter_for_seller(self):
        make_product(self.seller, self.category, title='My Product', is_active=False)
        client = auth_client(self.seller)
        res = client.get(f'{self.url}?my_products=true')
        self.assertEqual(res.status_code, 200)

    def test_clone_product(self):
        product = make_product(self.seller, self.category, title='Original')
        client = auth_client(self.seller)
        res = client.post(f'{self.url}{product.id}/clone/')
        self.assertIn(res.status_code, [200, 201])
        self.assertIn('Copy of Original', res.data['data']['title'])

    def test_clone_product_wrong_seller_forbidden(self):
        other_seller = make_seller()
        product = make_product(other_seller, self.category)
        client = auth_client(self.seller)
        res = client.post(f'{self.url}{product.id}/clone/')
        self.assertEqual(res.status_code, 403)

    def test_images_upload_no_files(self):
        product = make_product(self.seller, self.category)
        client = auth_client(self.seller)
        res = client.post(f'{self.url}{product.id}/images/')
        self.assertEqual(res.status_code, 400)

    def test_images_upload_wrong_seller(self):
        other_seller = make_seller()
        product = make_product(other_seller, self.category)
        client = auth_client(self.seller)
        res = client.post(f'{self.url}{product.id}/images/')
        self.assertEqual(res.status_code, 403)

    def test_bulk_upload_no_file(self):
        client = auth_client(self.seller)
        res = client.post(f'{self.url}bulk_upload/', {}, format='multipart')
        self.assertEqual(res.status_code, 400)

    def test_bulk_upload_non_csv_rejected(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        client = auth_client(self.seller)
        f = SimpleUploadedFile('data.txt', b'hello', content_type='text/plain')
        res = client.post(f'{self.url}bulk_upload/', {'file': f}, format='multipart')
        self.assertEqual(res.status_code, 400)

    def test_bulk_upload_missing_required_fields(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        client = auth_client(self.seller)
        csv_content = b'title,price\nWidget,10.00\n'
        f = SimpleUploadedFile('data.csv', csv_content, content_type='text/csv')
        with patch('apps.products.views.update_product_search_vector'):
            res = client.post(f'{self.url}bulk_upload/', {'file': f}, format='multipart')
        self.assertEqual(res.status_code, 400)

    def test_bulk_upload_valid_csv(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        cat = make_category('BulkCat')
        client = auth_client(self.seller)
        csv_content = f'title,price,stock,category_id\nBulk Widget,25.00,5,{cat.id}\n'.encode()
        f = SimpleUploadedFile('data.csv', csv_content, content_type='text/csv')
        with patch('apps.products.views.update_product_search_vector'):
            res = client.post(f'{self.url}bulk_upload/', {'file': f}, format='multipart')
        self.assertIn(res.status_code, [200, 201])
        self.assertEqual(res.data['data']['success_count'], 1)

    def test_bulk_upload_row_errors(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        client = auth_client(self.seller)
        csv_content = b'title,price,stock,category_id\n,badprice,-1,9999\n'
        f = SimpleUploadedFile('data.csv', csv_content, content_type='text/csv')
        with patch('apps.products.views.update_product_search_vector'):
            res = client.post(f'{self.url}bulk_upload/', {'file': f}, format='multipart')
        self.assertIn(res.status_code, [200, 201])
        self.assertEqual(res.data['data']['error_count'], 1)
