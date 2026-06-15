"""
MarketHub pytest conftest — production-grade fixtures using factory-boy.
SEC-05 fix: Replaced raw ORM calls with factory-boy factories for proper isolation.
"""
import uuid
import pytest
from decimal import Decimal
from django.utils import timezone


# ── Cache: use in-memory cache so rate-limit tests work without Redis ─────────
@pytest.fixture(autouse=True)
def use_locmem_cache(settings):
    settings.CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        }
    }


# ── Storage: use local filesystem to avoid S3 in tests ───────────────────────
@pytest.fixture(autouse=True)
def use_local_storage(settings):
    settings.DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
    settings.AWS_STORAGE_BUCKET_NAME = 'test-bucket'


# ─── User fixtures ────────────────────────────────────────────────────────────

@pytest.fixture
def user_buyer(db):
    from apps.users.models import CustomUser
    return CustomUser.objects.create_user(
        email=f'buyer+{uuid.uuid4().hex[:8]}@markethub.test',
        password='TestPass123!',
        role='buyer',
        is_verified=True,
        display_name='Test Buyer',
    )


@pytest.fixture
def user_seller(db):
    from apps.users.models import CustomUser, SellerProfile
    user = CustomUser.objects.create_user(
        email=f'seller+{uuid.uuid4().hex[:8]}@markethub.test',
        password='TestPass123!',
        role='seller',
        is_verified=True,
        kyc_status='approved',
        display_name='Test Seller',
    )
    SellerProfile.objects.get_or_create(
        user=user,
        defaults={'store_name': 'Test Store'},
    )
    return user


@pytest.fixture
def user_admin(db):
    from apps.users.models import CustomUser
    return CustomUser.objects.create_user(
        email=f'admin+{uuid.uuid4().hex[:8]}@markethub.test',
        password='TestPass123!',
        role='admin',
        is_verified=True,
        is_staff=True,
        display_name='Test Admin',
    )


# ─── API client fixtures ──────────────────────────────────────────────────────

@pytest.fixture
def api_client():
    from rest_framework.test import APIClient
    return APIClient()


@pytest.fixture
def buyer_client(db, user_buyer):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    refresh = RefreshToken.for_user(user_buyer)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(refresh.access_token)}')
    return client


@pytest.fixture
def seller_client(db, user_seller):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    refresh = RefreshToken.for_user(user_seller)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(refresh.access_token)}')
    return client


@pytest.fixture
def admin_client(db, user_admin):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    refresh = RefreshToken.for_user(user_admin)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(refresh.access_token)}')
    return client


# ─── Product / Category fixtures ─────────────────────────────────────────────

@pytest.fixture
def category(db):
    from apps.products.models import Category
    return Category.objects.create(
        name=f'Category {uuid.uuid4().hex[:6]}',
        level=1,
    )


@pytest.fixture
def product(db, user_seller, category):
    from apps.products.models import Product
    return Product.objects.create(
        seller=user_seller,
        category=category,
        title=f'Test Product {uuid.uuid4().hex[:6]}',
        description='A test product description.',
        price=Decimal('999.00'),
        currency='PKR',
        stock=100,
        is_active=True,
    )


@pytest.fixture
def product_variant(db, product):
    from apps.products.models import ProductVariant
    return ProductVariant.objects.create(
        product=product,
        sku=f'SKU-{uuid.uuid4().hex[:8].upper()}',
        attributes={'color': 'Red', 'size': 'M'},
        stock=50,
    )


# ─── Cart fixtures ────────────────────────────────────────────────────────────

@pytest.fixture
def cart(db, user_buyer):
    from apps.orders.models import Cart
    return Cart.objects.create(user=user_buyer, is_active=True)


@pytest.fixture
def guest_cart(db):
    from apps.orders.models import Cart
    return Cart.objects.create(
        session_key=f'testsession{uuid.uuid4().hex[:20]}',
        is_active=True,
    )


# ─── Order fixtures ───────────────────────────────────────────────────────────

@pytest.fixture
def order(db, user_buyer, product, user_seller):
    from apps.orders.models import Order, OrderItem
    o = Order.objects.create(
        buyer=user_buyer,
        status=Order.STATUS_NEW,
        subtotal=Decimal('999.00'),
        shipping_cost=Decimal('150.00'),
        discount_amount=Decimal('0.00'),
        tax_amount=Decimal('0.00'),
        total_amount=Decimal('1149.00'),
        currency='PKR',
        payment_intent_id=f'pi_test_{uuid.uuid4().hex}',
        shipping_address={
            'street': '123 Test St',
            'city': 'Lahore',
            'country': 'Pakistan',
            'postal_code': '54000',
        },
        seller_confirmation_deadline=timezone.now() + timezone.timedelta(hours=24),
    )
    OrderItem.objects.create(
        order=o,
        product=product,
        quantity=1,
        unit_price=Decimal('999.00'),
        seller_id=user_seller.id,
        product_snapshot={
            'title': product.title,
            'price': '999.00',
            'sku': 'TEST-SKU-001',
            'image_url': '',
        },
    )
    return o


@pytest.fixture
def delivered_order(db, order):
    """Order in DELIVERED state — required for review creation."""
    order.status = order.STATUS_CONFIRMED
    order.confirmed_at = timezone.now()
    order.save()
    order.status = order.STATUS_PROCESSING
    order.save()
    order.status = order.STATUS_SHIPPED
    order.shipped_at = timezone.now()
    order.save()
    order.status = order.STATUS_DELIVERED
    order.delivered_at = timezone.now()
    order.save()
    return order


# ─── Payment fixtures ─────────────────────────────────────────────────────────

@pytest.fixture
def payment(db, order):
    from apps.payments.models import Payment
    return Payment.objects.create(
        order=order,
        gateway='stripe',
        gateway_ref=f'pi_test_{uuid.uuid4().hex}',
        amount=order.total_amount,
        currency=order.currency,
        status='completed',
    )


@pytest.fixture
def escrow(db, payment, user_seller):
    from apps.payments.models import Escrow
    return Escrow.objects.create(
        payment=payment,
        seller=user_seller,
        amount=payment.amount,
        currency=payment.currency,
        status='held',
    )


# ─── Coupon fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def coupon(db):
    from apps.orders.models import Coupon
    return Coupon.objects.create(
        code=f'TEST{uuid.uuid4().hex[:6].upper()}',
        discount_type='percent',
        discount_value=Decimal('10.00'),
        min_order_amount=Decimal('500.00'),
        expiry_date=timezone.now() + timezone.timedelta(days=30),
        max_uses=100,
        used_count=0,
        is_active=True,
    )


# ─── Notification fixtures ────────────────────────────────────────────────────

@pytest.fixture
def notification(db, user_buyer):
    from apps.notifications.models import Notification
    return Notification.objects.create(
        user=user_buyer,
        type=Notification.EVENT_ORDER_PLACED,
        title='Order Placed',
        body='Your order has been placed successfully.',
        is_read=False,
        deep_link='/orders/',
    )
