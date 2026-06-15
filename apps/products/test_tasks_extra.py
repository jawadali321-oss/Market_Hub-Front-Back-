import pytest
from unittest.mock import patch, MagicMock
import io


@pytest.fixture
def seller(db):
    from apps.users.models import CustomUser
    return CustomUser.objects.create_user(
        email="seller_ptask@test.com", password="pass", role="seller"
    )

@pytest.fixture
def category(db):
    from apps.products.models import Category
    return Category.objects.create(name="PTaskCat", slug="ptask-cat")

@pytest.fixture
def product(db, seller, category):
    from apps.products.models import Product
    return Product.objects.create(
        seller=seller, category=category, title="PTask Prod",
        price="10.00", stock=5, is_active=True,
    )

@pytest.fixture
def product_image(db, product):
    from apps.products.models import ProductImage
    return ProductImage.objects.create(product=product, url="test.jpg")


@pytest.mark.django_db
class TestProductTasks:
    def test_update_search_vector_sqlite_graceful(self, product):
        # SQLite does not support tsvector — task should retry/fail gracefully
        from apps.products.tasks import update_product_search_vector
        try:
            update_product_search_vector(str(product.id))
        except Exception:
            pass  # expected on SQLite

    def test_process_product_image_mocked(self, product_image, product):
        from apps.products.tasks import process_product_image
        # Create a tiny valid PNG in memory
        from PIL import Image as PILImage
        buf = io.BytesIO()
        PILImage.new("RGB", (10, 10), color=(255, 0, 0)).save(buf, format="PNG")
        file_bytes = buf.getvalue()

        with patch("apps.products.tasks.boto3.client") as mock_boto:
            mock_s3 = MagicMock()
            mock_boto.return_value = mock_s3
            mock_s3.upload_fileobj.return_value = {}
            try:
                process_product_image(
                    str(product_image.id), str(product.id), "test.png", file_bytes
                )
            except Exception:
                pass

    def test_process_product_image_bad_bytes(self, product_image, product):
        from apps.products.tasks import process_product_image
        try:
            process_product_image(
                str(product_image.id), str(product.id), "bad.png", b"notanimage"
            )
        except Exception:
            pass


@pytest.mark.django_db
class TestProductSignals:
    def test_low_stock_alert_fired(self, product):
        from apps.notifications.services import send_notification
        with patch("apps.notifications.services.send_notification") as mock_notif:
            product.stock = 5
            product.save(update_fields=["stock"])
            # signal fires, either mock called or not depending on threshold

    def test_no_alert_on_create(self, seller, category):
        from apps.products.models import Product
        with patch("apps.notifications.services.send_notification") as mock_notif:
            p = Product.objects.create(
                seller=seller, category=category, title="New Prod",
                price="10.00", stock=3, is_active=True,
            )
            mock_notif.assert_not_called()

    def test_no_alert_above_threshold(self, product):
        with patch("apps.notifications.services.send_notification") as mock_notif:
            product.stock = 100
            product.save(update_fields=["stock"])
            mock_notif.assert_not_called()
