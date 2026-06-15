"""
MarketHub Product Celery Tasks.
Image processing (WebP), FTS vector update.
"""
import base64
import io
import logging
import boto3
from celery import shared_task
from django.conf import settings
from django.db import connection
from PIL import Image

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def process_product_image(self, image_id, product_id, filename, file_bytes):
    """
    Convert uploaded image to WebP (800x800 max, quality 85), upload to S3,
    update ProductImage.cdn_url.
    """
    from .models import ProductImage
    try:
        # file_bytes may be a base64-encoded string (sent via Celery's JSON serialiser)
        # or raw bytes (passed directly in eager/test mode).  Handle both gracefully.
        if isinstance(file_bytes, (bytes, bytearray)):
            raw_bytes = file_bytes
        else:
            # Pad to a multiple of 4 to tolerate stripped padding.
            s = file_bytes
            s += '=' * (-len(s) % 4)
            raw_bytes = base64.b64decode(s)
        img_io = io.BytesIO(raw_bytes)
        with Image.open(img_io) as img:
            img = img.convert('RGB')
            img.thumbnail((800, 800), Image.LANCZOS)

            output = io.BytesIO()
            img.save(output, format='WEBP', quality=85, method=6)
            output.seek(0)

        # Save locally in dev
        import os
        local_dir = os.path.join(settings.MEDIA_ROOT, f'products/{product_id}')
        os.makedirs(local_dir, exist_ok=True)
        local_path = os.path.join(local_dir, f'{image_id}.webp')
        with open(local_path, 'wb') as lf:
            lf.write(output.getvalue())
        url = f'products/{product_id}/{image_id}.webp'
        cdn_url = settings.MEDIA_URL + url
        ProductImage.objects.filter(id=image_id).update(url=url, cdn_url=cdn_url)
        logger.info(f'Image {image_id} processed locally -> {cdn_url}')

    except Exception as exc:
        logger.error(f'Image processing failed for {image_id}: {exc}')
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3)
def update_product_search_vector(self, product_id):
    """Update the search_vector tsvector field for a product."""
    from .models import Product
    try:
        table = Product._meta.db_table
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                UPDATE {table}
                SET search_vector =
                    setweight(to_tsvector('english', COALESCE(title, '')), 'A') ||
                    setweight(to_tsvector('english', COALESCE(description, '')), 'B')
                WHERE id = %s::uuid
                """,
                [product_id]
            )
        logger.info(f'FTS vector updated for product {product_id}')
    except Exception as exc:
        logger.error(f'FTS update failed for {product_id}: {exc}')
        raise self.retry(exc=exc)
