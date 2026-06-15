"""
MarketHub Product Models.
Category (4-level tree), Product (UUID PK, FTS), ProductImage, ProductVariant.
"""
import uuid
from django.db import models
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.utils.text import slugify
from django.conf import settings
from django.utils import timezone


class Category(models.Model):
    """Self-referential category tree, max 4 levels."""
    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=200)
    parent = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.CASCADE, related_name='children'
    )
    slug = models.SlugField(max_length=250, unique=True, blank=True)
    level = models.PositiveSmallIntegerField(default=1)  # 1-4
    icon_url = models.URLField(blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Category'
        verbose_name_plural = 'Categories'
        ordering = ['display_order', 'name']
        unique_together = [('name', 'parent')]
        indexes = [models.Index(fields=['parent', 'is_active'])]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)
            slug = base
            counter = 1
            while Category.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f'{base}-{counter}'
                counter += 1
            self.slug = slug
        if self.parent:
            self.level = self.parent.level + 1
        else:
            self.level = 1
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    def get_ancestors(self):
        ancestors = []
        cat = self
        while cat.parent:
            cat = cat.parent
            ancestors.insert(0, cat)
        return ancestors

    def get_children_recursive(self):
        result = []
        for child in self.children.filter(is_active=True):
            result.append(child)
            result.extend(child.get_children_recursive())
        return result


class Product(models.Model):
    """Main product listing with FTS search vector."""
    CURRENCY_CHOICES = [
        ('PKR', 'Pakistani Rupee'),
        ('USD', 'US Dollar'),
        ('EUR', 'Euro'),
        ('GBP', 'British Pound'),
        ('AED', 'UAE Dirham'),
        ('SAR', 'Saudi Riyal'),
        ('MYR', 'Malaysian Ringgit'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='products', limit_choices_to={'role': 'seller'}
    )
    category = models.ForeignKey(
        Category, on_delete=models.SET_NULL, null=True, related_name='products'
    )
    title = models.CharField(max_length=500, db_index=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default='PKR')
    compare_at_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    sale_start = models.DateTimeField(null=True, blank=True)
    sale_end = models.DateTimeField(null=True, blank=True)
    stock = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    view_count = models.PositiveIntegerField(default=0)
    # Shipping info
    weight_kg = models.DecimalField(max_digits=8, decimal_places=3, default=0)
    length_cm = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    width_cm = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    height_cm = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    # FTS
    search_vector = SearchVectorField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Product'
        verbose_name_plural = 'Products'
        ordering = ['-created_at']
        indexes = [
            GinIndex(fields=['search_vector'], name='product_search_gin'),
            models.Index(fields=['seller', 'is_active']),
            models.Index(fields=['category', 'is_active']),
            models.Index(fields=['price', 'currency']),
        ]

    def __str__(self):
        return self.title

    @property
    def is_on_sale(self):
        now = timezone.now()
        if self.discount_pct > 0:
            if self.sale_start and self.sale_end:
                return self.sale_start <= now <= self.sale_end
            return True
        return False

    @property
    def current_price(self):
        if self.is_on_sale and self.discount_pct > 0:
            discount = self.price * (self.discount_pct / 100)
            return round(self.price - discount, 2)
        return self.price

    @property
    def primary_image(self):
        img = self.images.filter(is_primary=True).first()
        if not img:
            img = self.images.first()
        return img.url if img else None

    def soft_delete(self):
        self.is_active = False
        self.save(update_fields=['is_active'])


class ProductImage(models.Model):
    """Product images — max 10 per product, stored on S3/CDN as WebP."""
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    url = models.CharField(max_length=500)  # S3 key
    cdn_url = models.URLField(blank=True)   # CDN / presigned URL
    is_primary = models.BooleanField(default=False)
    display_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'created_at']
        verbose_name = 'Product Image'

    def save(self, *args, **kwargs):
        if self.is_primary:
            ProductImage.objects.filter(
                product=self.product, is_primary=True
            ).exclude(pk=self.pk).update(is_primary=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f'Image {self.display_order} for {self.product.title}'


class ProductVariant(models.Model):
    """SKU-level variants with JSONB attributes (size, color, etc.)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants')
    sku = models.CharField(max_length=100, unique=True)
    attributes = models.JSONField(default=dict)  # {"size": "XL", "color": "Red"}
    stock = models.PositiveIntegerField(default=0)
    price_override = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Product Variant'
        indexes = [
            GinIndex(fields=['attributes'], name='variant_attrs_gin'),
        ]

    def __str__(self):
        return f'{self.product.title} — {self.sku}'

    @property
    def effective_price(self):
        return self.price_override if self.price_override else self.product.current_price

class ProductView(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='product_views')
    user = models.ForeignKey('users.CustomUser', on_delete=models.CASCADE, null=True, blank=True)
    session_key = models.CharField(max_length=40, null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    viewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['product', 'user']),
            models.Index(fields=['product', 'session_key']),
        ]
