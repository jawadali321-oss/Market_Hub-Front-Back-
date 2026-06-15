"""
MarketHub Order Models.
Cart, CartItem, Coupon, Order (8-state machine), OrderItem, ReturnRequest.

FIXES APPLIED:
  BUG-05: Cart.user changed from OneToOneField -> ForeignKey with one-active
           enforced at application level (avoids IntegrityError on guest merge)
  BUG-06: ReturnRequest.order changed from OneToOneField -> ForeignKey
           (allows re-filing a return after rejection)
"""
import uuid
from django.db import models
from django.conf import settings
from django.utils import timezone


class Cart(models.Model):
    """Shopping cart — supports both authenticated users and guests (session_key)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # FIX BUG-05: ForeignKey instead of OneToOneField; application enforces one
    # active cart per user (CartManager.get_or_create_for_user).
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.CASCADE, related_name='carts'
    )
    session_key = models.CharField(max_length=40, blank=True, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Cart'
        indexes = [
            models.Index(fields=['user', 'is_active']),
            models.Index(fields=['session_key', 'is_active']),
        ]

    def __str__(self):
        return f'Cart {self.id} ({self.user or self.session_key})'

    @property
    def total(self):
        return sum(
            item.subtotal
            for item in self.items.select_related('product', 'variant').all()
        )

    @property
    def item_count(self):
        return self.items.count()


class CartItem(models.Model):
    """Single line item in a cart."""
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey('products.Product', on_delete=models.CASCADE)
    variant = models.ForeignKey(
        'products.ProductVariant', null=True, blank=True, on_delete=models.SET_NULL
    )
    quantity = models.PositiveIntegerField(default=1)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('cart', 'product', 'variant')]
        verbose_name = 'Cart Item'

    @property
    def unit_price(self):
        if self.variant and self.variant.price_override:
            return self.variant.price_override
        return self.product.current_price

    @property
    def subtotal(self):
        return self.unit_price * self.quantity

    def __str__(self):
        return f'{self.quantity}x {self.product.title}'


class Coupon(models.Model):
    DISCOUNT_FLAT    = 'flat'
    DISCOUNT_PERCENT = 'percent'
    DISCOUNT_CHOICES = [(DISCOUNT_FLAT, 'Flat'), (DISCOUNT_PERCENT, 'Percentage')]
    SCOPE_SITEWIDE = 'sitewide'
    SCOPE_CATEGORY = 'category'
    SCOPE_PRODUCT  = 'product'
    SCOPE_SELLER   = 'seller'
    SCOPE_CHOICES  = [
        (SCOPE_SITEWIDE, 'Sitewide'),
        (SCOPE_CATEGORY, 'Category'),
        (SCOPE_PRODUCT,  'Product'),
        (SCOPE_SELLER,   'Seller'),
    ]
    code             = models.CharField(max_length=50, unique=True, db_index=True)
    title            = models.CharField(max_length=200, blank=True)
    description      = models.TextField(blank=True)
    is_active        = models.BooleanField(default=True)
    created_at       = models.DateTimeField(auto_now_add=True)
    created_by       = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='created_coupons'
    )
    discount_type    = models.CharField(max_length=10, choices=DISCOUNT_CHOICES)
    discount_value   = models.DecimalField(max_digits=10, decimal_places=2)
    max_discount_cap = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    scope            = models.CharField(max_length=10, choices=SCOPE_CHOICES, default=SCOPE_SITEWIDE)
    applicable_categories = models.ManyToManyField('products.Category', blank=True, related_name='coupons')
    applicable_products   = models.ManyToManyField('products.Product',  blank=True, related_name='coupons')
    applicable_seller     = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='seller_coupons'
    )
    min_order_amount  = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    start_date        = models.DateTimeField(null=True, blank=True)
    expiry_date       = models.DateTimeField()
    max_uses          = models.PositiveIntegerField(default=0)
    max_uses_per_user = models.PositiveIntegerField(default=0)
    used_count        = models.PositiveIntegerField(default=0)
    first_order_only  = models.BooleanField(default=False)

    class Meta:
        verbose_name = 'Coupon'

    def __str__(self):
        return self.code

    @property
    def is_valid(self):
        from django.utils import timezone
        now = timezone.now()
        if not self.is_active: return False
        if self.start_date and now < self.start_date: return False
        if now > self.expiry_date: return False
        if self.max_uses > 0 and self.used_count >= self.max_uses: return False
        return True

    def is_valid_for_user(self, user):
        if not self.is_valid:
            return False, 'Coupon is expired or invalid.'
        if self.first_order_only:
            from django.apps import apps
            Order = apps.get_model('orders', 'Order')
            if Order.objects.filter(buyer=user).exists():
                return False, 'This coupon is for first order only.'
        if self.max_uses_per_user > 0:
            if self.usages.filter(user=user).count() >= self.max_uses_per_user:
                return False, 'You have already used this coupon the maximum number of times.'
        return True, None

    def is_valid_for_user(self, user):
        if not self.is_valid:
            return False, 'Coupon is expired or invalid.'
        if self.first_order_only:
            from apps.orders.models import Order as O
            if O.objects.filter(buyer=user).exists():
                return False, 'This coupon is for first order only.'
        if self.max_uses_per_user > 0:
            if self.usages.filter(user=user).count() >= self.max_uses_per_user:
                return False, 'You have already used this coupon the maximum number of times.'
        return True, None

    def is_applicable_to_cart(self, cart_items):
        if self.scope == self.SCOPE_SITEWIDE:
            return True
        product_ids  = [i.product_id for i in cart_items]
        category_ids = [i.product.category_id for i in cart_items]
        seller_ids   = [i.product.seller_id for i in cart_items]
        if self.scope == self.SCOPE_CATEGORY:
            allowed = set(self.applicable_categories.values_list('id', flat=True))
            return bool(allowed & set(category_ids))
        if self.scope == self.SCOPE_PRODUCT:
            allowed = set(self.applicable_products.values_list('id', flat=True))
            return bool(allowed & set(product_ids))
        if self.scope == self.SCOPE_SELLER:
            if self.applicable_seller_id:
                return self.applicable_seller_id in seller_ids
        return False

    def calculate_discount(self, order_total):
        if not self.is_valid: return 0
        if order_total < self.min_order_amount: return 0
        if self.discount_type == self.DISCOUNT_FLAT:
            discount = min(self.discount_value, order_total)
        else:
            discount = round(order_total * (self.discount_value / 100), 2)
        if self.max_discount_cap:
            discount = min(discount, self.max_discount_cap)
        return discount


class CouponUsage(models.Model):
    coupon  = models.ForeignKey(Coupon, on_delete=models.CASCADE, related_name='usages')
    user    = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='coupon_usages')
    order   = models.ForeignKey('Order', on_delete=models.SET_NULL, null=True, related_name='coupon_usages')
    used_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Coupon Usage'
        indexes = [models.Index(fields=['coupon', 'user'])]


class Order(models.Model):
    """Order with 8-state state machine."""
    STATUS_NEW = 'new'
    STATUS_CONFIRMED = 'confirmed'
    STATUS_PROCESSING = 'processing'
    STATUS_SHIPPED = 'shipped'
    STATUS_DELIVERED = 'delivered'
    STATUS_CANCELLED = 'cancelled'
    STATUS_RETURNED = 'returned'
    STATUS_REFUNDED = 'refunded'

    STATUS_CHOICES = [
        (STATUS_NEW, 'New'),
        (STATUS_CONFIRMED, 'Confirmed'),
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_SHIPPED, 'Shipped'),
        (STATUS_DELIVERED, 'Delivered'),
        (STATUS_CANCELLED, 'Cancelled'),
        (STATUS_RETURNED, 'Returned'),
        (STATUS_REFUNDED, 'Refunded'),
    ]

    # Valid transitions: {from_status: [to_statuses]}
    VALID_TRANSITIONS = {
        STATUS_NEW: [STATUS_CONFIRMED, STATUS_CANCELLED],
        STATUS_CONFIRMED: [STATUS_PROCESSING, STATUS_CANCELLED],
        STATUS_PROCESSING: [STATUS_SHIPPED, STATUS_CANCELLED],
        STATUS_SHIPPED: [STATUS_DELIVERED],
        STATUS_DELIVERED: [STATUS_RETURNED],
        STATUS_RETURNED: [STATUS_REFUNDED],
        STATUS_CANCELLED: [],
        STATUS_REFUNDED: [],
    }

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders'
    )
    coupon = models.ForeignKey(Coupon, null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_NEW, db_index=True
    )
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    shipping_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)

    payment_intent_id = models.CharField(
        max_length=200, unique=True, null=True, blank=True
    )
    shipping_address = models.JSONField(default=dict)
    currency = models.CharField(max_length=3, default='PKR')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    shipped_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    seller_confirmation_deadline = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Order'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['buyer', 'status']),
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['payment_intent_id']),
        ]

    def __str__(self):
        return f'Order {self.id} [{self.status}]'

    def can_transition_to(self, new_status):
        return new_status in self.VALID_TRANSITIONS.get(self.status, [])

    def transition_to(self, new_status):
        if not self.can_transition_to(new_status):
            raise ValueError(f'Invalid transition: {self.status} -> {new_status}')
        now = timezone.now()
        self.status = new_status
        if new_status == self.STATUS_CONFIRMED:
            self.confirmed_at = now
        elif new_status == self.STATUS_SHIPPED:
            self.shipped_at = now
        elif new_status == self.STATUS_DELIVERED:
            self.delivered_at = now
        elif new_status == self.STATUS_CANCELLED:
            self.cancelled_at = now
        self.save()


class OrderItem(models.Model):
    """Denormalised order line item with product snapshot."""
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey('products.Product', on_delete=models.PROTECT)
    variant = models.ForeignKey(
        'products.ProductVariant', null=True, blank=True, on_delete=models.SET_NULL
    )
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    seller_id = models.UUIDField()  # Denormalised for query performance
    product_snapshot = models.JSONField(default=dict)

    class Meta:
        verbose_name = 'Order Item'

    @property
    def subtotal(self):
        return self.unit_price * self.quantity

    def __str__(self):
        return f'{self.quantity}x {self.product.title}'


class ReturnRequest(models.Model):
    """
    Buyer-initiated return/refund request with evidence.
    FIX BUG-06: ForeignKey (not OneToOneField) — allows re-filing after rejection.
    """
    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_REJECTED, 'Rejected'),
    ]

    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name='return_requests'
    )
    raised_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.TextField()
    evidence_urls = models.JSONField(default=list)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    admin_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Return Request'
        ordering = ['-created_at']

    def __str__(self):
        return f'Return for Order {self.order.id} [{self.status}]'


class CouponUsage(models.Model):
    """Tracks per-user coupon usage to enforce max_uses_per_user."""
    coupon = models.ForeignKey('Coupon', on_delete=models.CASCADE, related_name='usages')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='coupon_usages')
    order = models.ForeignKey('Order', on_delete=models.SET_NULL, null=True, related_name='coupon_usages')
    used_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Coupon Usage'
        indexes = [models.Index(fields=['coupon', 'user'])]
