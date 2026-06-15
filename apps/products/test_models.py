"""
Tests for products app models.
"""
import pytest
from decimal import Decimal


@pytest.mark.django_db
class TestProductModel:
    def test_str(self, product):
        assert 'Test Product' in str(product)

    def test_is_on_sale_false_by_default(self, product):
        assert product.is_on_sale is False

    def test_is_on_sale_true(self, product):
        from django.utils import timezone
        from datetime import timedelta
        product.discount_pct = Decimal('10.00')
        product.sale_start = timezone.now() - timedelta(days=1)
        product.sale_end = timezone.now() + timedelta(days=1)
        product.save()
        assert product.is_on_sale is True

    def test_current_price_no_sale(self, product):
        assert product.current_price == product.price

    def test_current_price_on_sale(self, product):
        from django.utils import timezone
        from datetime import timedelta
        product.discount_pct = Decimal('10.00')
        product.sale_start = timezone.now() - timedelta(days=1)
        product.sale_end = timezone.now() + timedelta(days=1)
        product.save()
        assert product.current_price < product.price

    def test_primary_image_no_images(self, product):
        assert product.primary_image is None

    def test_primary_image_with_image(self, product):
        from apps.products.models import ProductImage
        img = ProductImage.objects.create(
            product=product,
            url='products/test.jpg',
            cdn_url='https://cdn.example.com/test.jpg',
            is_primary=True,
        )
        product.refresh_from_db()
        assert product.primary_image == 'https://cdn.example.com/test.jpg'

    def test_soft_delete(self, product):
        product.soft_delete()
        product.refresh_from_db()
        assert product.is_active is False


@pytest.mark.django_db
class TestCategoryModel:
    def test_str(self, category):
        assert str(category)  # name is dynamic, just verify it renders

    def test_get_ancestors_root(self, category):
        ancestors = category.get_ancestors()
        assert category not in ancestors

    def test_get_children_recursive(self, category):
        from apps.products.models import Category
        child = Category.objects.create(
            name='Phones',
            slug='phones',
            parent=category,
            level=2,
        )
        children = list(category.get_children_recursive())
        assert child in children

    def test_nested_category(self, category):
        from apps.products.models import Category
        child = Category.objects.create(
            name='Phones',
            slug='phones',
            parent=category,
            level=2,
        )
        ancestors = child.get_ancestors()
        assert category in ancestors


@pytest.mark.django_db
class TestProductVariant:
    def test_effective_price_no_override(self, product):
        from apps.products.models import ProductVariant
        variant = ProductVariant.objects.create(
            product=product,
            sku='VAR-001',
            attributes={'color': 'red'},
            stock=10,
        )
        assert variant.effective_price == product.current_price

    def test_effective_price_with_override(self, product):
        from apps.products.models import ProductVariant
        variant = ProductVariant.objects.create(
            product=product,
            sku='VAR-002',
            attributes={'color': 'blue'},
            stock=5,
            price_override=Decimal('45.00'),
        )
        assert variant.effective_price == Decimal('45.00')

    def test_variant_str(self, product):
        from apps.products.models import ProductVariant
        variant = ProductVariant.objects.create(
            product=product,
            sku='VAR-003',
            attributes={'size': 'L'},
            stock=5,
        )
        s = str(variant)
        assert len(s) > 0
