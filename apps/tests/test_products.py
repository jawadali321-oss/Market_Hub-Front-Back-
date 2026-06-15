"""
Unit Tests — products app
Models: Category, Product, ProductImage, ProductVariant
"""
import uuid
from decimal import Decimal
from django.test import TestCase
from django.utils import timezone


def make_seller():
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    return CustomUser.objects.create_user(
        email=f'seller_{uid}@test.com',
        password='StrongPass123!',
        role='seller',
        is_active=True,
    )

def make_category(name=None, parent=None):
    from apps.products.models import Category
    uid = uuid.uuid4().hex[:6]
    return Category.objects.create(
        name=name or f'Cat {uid}',
        parent=parent,
    )

def make_product(seller=None, category=None, **kwargs):
    from apps.products.models import Product
    uid = uuid.uuid4().hex[:6]
    defaults = dict(
        title=f'Product {uid}',
        price=Decimal('100.00'),
        stock=10,
        is_active=True,
    )
    defaults.update(kwargs)
    return Product.objects.create(
        seller=seller or make_seller(),
        category=category or make_category(),
        **defaults,
    )


# ── Category ──────────────────────────────────────────────────────────────────

class TestCategory(TestCase):

    def test_slug_auto_generated(self):
        cat = make_category(name='Electronics')
        self.assertTrue(len(cat.slug) > 0)
        self.assertIn('electronics', cat.slug)

    def test_slug_unique_on_collision(self):
        c1 = make_category(name='Shoes')
        c2 = Category = make_category(name='Shoes')
        self.assertNotEqual(c1.slug, c2.slug)

    def test_level_default_is_1(self):
        cat = make_category()
        self.assertEqual(cat.level, 1)

    def test_child_level_is_2(self):
        parent = make_category()
        child = make_category(parent=parent)
        self.assertEqual(child.level, 2)

    def test_grandchild_level_is_3(self):
        parent = make_category()
        child = make_category(parent=parent)
        grandchild = make_category(parent=child)
        self.assertEqual(grandchild.level, 3)

    def test_str(self):
        cat = make_category(name='Books')
        self.assertEqual(str(cat), 'Books')

    def test_get_ancestors_empty_for_root(self):
        cat = make_category()
        self.assertEqual(cat.get_ancestors(), [])

    def test_get_ancestors_returns_parent(self):
        parent = make_category()
        child = make_category(parent=parent)
        ancestors = child.get_ancestors()
        self.assertEqual(len(ancestors), 1)
        self.assertEqual(ancestors[0].id, parent.id)

    def test_get_children_recursive(self):
        parent = make_category()
        child = make_category(parent=parent)
        result = parent.get_children_recursive()
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].id, child.id)

    def test_is_active_default_true(self):
        cat = make_category()
        self.assertTrue(cat.is_active)

    def test_unique_together_name_parent(self):
        parent = make_category()
        from apps.products.models import Category
        Category.objects.create(name='Duplicate', parent=parent)
        with self.assertRaises(Exception):
            Category.objects.create(name='Duplicate', parent=parent)


# ── Product ───────────────────────────────────────────────────────────────────

class TestProduct(TestCase):

    def test_create_product(self):
        p = make_product()
        self.assertTrue(p.is_active)
        self.assertEqual(p.currency, 'PKR')
        self.assertEqual(p.stock, 10)
        self.assertEqual(p.discount_pct, 0)
        self.assertIsNone(p.search_vector)

    def test_no_slug_field(self):
        p = make_product()
        self.assertFalse(hasattr(p, 'slug'))

    def test_no_sku_field(self):
        p = make_product()
        self.assertFalse(hasattr(p, 'sku'))

    def test_str(self):
        p = make_product()
        self.assertEqual(str(p), p.title)

    def test_current_price_no_sale(self):
        p = make_product(price=Decimal('100.00'), discount_pct=0)
        self.assertEqual(p.current_price, Decimal('100.00'))

    def test_current_price_with_discount(self):
        p = make_product(price=Decimal('100.00'), discount_pct=Decimal('10'))
        self.assertEqual(p.current_price, Decimal('90.00'))

    def test_is_on_sale_no_discount(self):
        p = make_product(discount_pct=0)
        self.assertFalse(p.is_on_sale)

    def test_is_on_sale_with_discount_no_dates(self):
        p = make_product(discount_pct=Decimal('10'))
        self.assertTrue(p.is_on_sale)

    def test_is_on_sale_within_date_range(self):
        now = timezone.now()
        p = make_product(
            discount_pct=Decimal('10'),
            sale_start=now - timezone.timedelta(days=1),
            sale_end=now + timezone.timedelta(days=1),
        )
        self.assertTrue(p.is_on_sale)

    def test_is_on_sale_outside_date_range(self):
        now = timezone.now()
        p = make_product(
            discount_pct=Decimal('10'),
            sale_start=now + timezone.timedelta(days=1),
            sale_end=now + timezone.timedelta(days=2),
        )
        self.assertFalse(p.is_on_sale)

    def test_soft_delete(self):
        p = make_product()
        p.soft_delete()
        p.refresh_from_db()
        self.assertFalse(p.is_active)

    def test_primary_image_none_when_no_images(self):
        p = make_product()
        self.assertIsNone(p.primary_image)

    def test_uuid_primary_key(self):
        p = make_product()
        self.assertIsNotNone(p.id)
        self.assertEqual(len(str(p.id)), 36)


# ── ProductImage ──────────────────────────────────────────────────────────────

class TestProductImage(TestCase):

    def test_create_image(self):
        from apps.products.models import ProductImage
        p = make_product()
        img = ProductImage.objects.create(
            product=p,
            url='s3://bucket/img.webp',
            cdn_url='https://cdn.example.com/img.webp',
            is_primary=True,
        )
        self.assertTrue(img.is_primary)
        self.assertEqual(img.product, p)

    def test_only_one_primary_image(self):
        from apps.products.models import ProductImage
        p = make_product()
        img1 = ProductImage.objects.create(
            product=p, url='s3://bucket/img1.webp', is_primary=True)
        img2 = ProductImage.objects.create(
            product=p, url='s3://bucket/img2.webp', is_primary=True)
        img1.refresh_from_db()
        self.assertFalse(img1.is_primary)
        self.assertTrue(img2.is_primary)

    def test_primary_image_property(self):
        from apps.products.models import ProductImage
        p = make_product()
        ProductImage.objects.create(
            product=p, url='s3://bucket/img.webp',
            cdn_url='https://cdn.example.com/img.webp',
            is_primary=True,
        )
        self.assertEqual(p.primary_image, 'https://cdn.example.com/img.webp')

    def test_str(self):
        from apps.products.models import ProductImage
        p = make_product()
        img = ProductImage.objects.create(product=p, url='s3://x.webp')
        self.assertIn(p.title, str(img))


# ── ProductVariant ────────────────────────────────────────────────────────────

class TestProductVariant(TestCase):

    def test_create_variant(self):
        from apps.products.models import ProductVariant
        p = make_product(price=Decimal('100.00'))
        uid = uuid.uuid4().hex[:6]
        v = ProductVariant.objects.create(
            product=p,
            sku=f'SKU-{uid}',
            attributes={'size': 'XL', 'color': 'Red'},
            stock=5,
        )
        self.assertEqual(v.stock, 5)
        self.assertEqual(v.attributes['size'], 'XL')

    def test_sku_unique(self):
        from apps.products.models import ProductVariant
        p = make_product()
        ProductVariant.objects.create(product=p, sku='DUPSKU', stock=1)
        with self.assertRaises(Exception):
            ProductVariant.objects.create(product=p, sku='DUPSKU', stock=1)

    def test_effective_price_no_override(self):
        from apps.products.models import ProductVariant
        p = make_product(price=Decimal('100.00'), discount_pct=0)
        uid = uuid.uuid4().hex[:6]
        v = ProductVariant.objects.create(product=p, sku=f'SKU-{uid}', stock=1)
        self.assertEqual(v.effective_price, Decimal('100.00'))

    def test_effective_price_with_override(self):
        from apps.products.models import ProductVariant
        p = make_product(price=Decimal('100.00'))
        uid = uuid.uuid4().hex[:6]
        v = ProductVariant.objects.create(
            product=p, sku=f'SKU-{uid}', stock=1,
            price_override=Decimal('75.00'),
        )
        self.assertEqual(v.effective_price, Decimal('75.00'))

    def test_str(self):
        from apps.products.models import ProductVariant
        p = make_product()
        uid = uuid.uuid4().hex[:6]
        v = ProductVariant.objects.create(product=p, sku=f'SKU-{uid}', stock=1)
        self.assertIn(p.title, str(v))
