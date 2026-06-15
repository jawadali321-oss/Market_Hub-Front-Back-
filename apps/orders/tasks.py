"""
MarketHub Order Celery Tasks.
Auto-cancel unconfirmed orders.
"""
import logging
from celery import shared_task
from django.db import transaction
from django.db.models import F
from django.utils import timezone

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def auto_cancel_unconfirmed_orders(self, order_id=None):
    """
    Cancel orders that weren't confirmed within 24h.
    Called with specific order_id (from checkout) or as periodic sweep.
    """
    from .models import Order
    from apps.products.models import Product, ProductVariant

    try:
        if order_id:
            # Specific order check
            try:
                order = Order.objects.get(id=order_id, status=Order.STATUS_NEW)
                if order.seller_confirmation_deadline and timezone.now() > order.seller_confirmation_deadline:
                    _cancel_and_restore(order)
            except Order.DoesNotExist:
                pass
        else:
            # Periodic sweep: find all expired NEW orders
            expired_orders = Order.objects.filter(
                status=Order.STATUS_NEW,
                seller_confirmation_deadline__lt=timezone.now()
            )
            count = 0
            for order in expired_orders:
                _cancel_and_restore(order)
                count += 1
            if count:
                logger.info(f'Auto-cancelled {count} unconfirmed orders.')
    except Exception as exc:
        logger.error(f'auto_cancel_unconfirmed_orders error: {exc}')
        raise self.retry(exc=exc)


def _cancel_and_restore(order):
    """Cancel order and restore stock."""
    from .models import Order
    from apps.products.models import Product, ProductVariant

    with transaction.atomic():
        order.status = Order.STATUS_CANCELLED
        order.cancelled_at = timezone.now()
        order.save(update_fields=['status', 'cancelled_at'])

        for item in order.items.select_related('product', 'variant').all():
            if item.variant_id:
                ProductVariant.objects.filter(id=item.variant_id).update(
                    stock=F('stock') + item.quantity
                )
            else:
                Product.objects.filter(id=item.product_id).update(
                    stock=F('stock') + item.quantity
                )

    # Notify buyer (fire-and-forget)
    try:
        from apps.notifications.services import send_notification
        send_notification(str(order.buyer_id), 'ORDER_CANCELLED', {'order_id': str(order.id), 'reason': 'Seller did not confirm in time.'})
    except Exception:
        pass

@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def upload_return_evidence(self, return_request_id: str, file_data: list):
    """
    FIX 8: Upload return evidence files to S3 asynchronously.
    file_data: list of {name, content (bytes), content_type}
    """
    import io
    import boto3
    from django.conf import settings
    from apps.orders.models import ReturnRequest

    try:
        ret = ReturnRequest.objects.get(id=return_request_id)
    except ReturnRequest.DoesNotExist:
        return

    s3 = boto3.client(
        's3',
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.AWS_S3_REGION_NAME,
    )
    evidence_urls = list(ret.evidence_urls or [])

    for fd in file_data:
        try:
            key = f'returns/{ret.order_id}/{fd["name"]}'
            s3.upload_fileobj(
                io.BytesIO(fd['content'] if isinstance(fd['content'], bytes) else fd['content'].encode()),
                settings.AWS_STORAGE_BUCKET_NAME,
                key,
                ExtraArgs={'ContentType': fd.get('content_type', 'application/octet-stream')},
            )
            url = f'https://{settings.AWS_S3_CUSTOM_DOMAIN}/{key}'
            evidence_urls.append(url)
        except Exception as exc:
            logger.warning(f'Evidence upload failed for {fd["name"]}: {exc}')

    ret.evidence_urls = evidence_urls
    ret.save(update_fields=['evidence_urls'])


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_order_confirmation_email(self, order_id):
    """Send order confirmation email with invoice PDF to buyer."""
    import logging
    log = logging.getLogger(__name__)
    try:
        from .models import Order
        from django.core.mail import EmailMultiAlternatives
        from django.conf import settings

        order = Order.objects.select_related('buyer').prefetch_related('items').get(id=order_id)
        buyer = order.buyer
        name = getattr(buyer, 'display_name', None) or buyer.email
        addr = order.shipping_address or {}
        address_str = addr.get('street', '') + ', ' + addr.get('city', '')
        currency = order.currency or 'PKR'
        total = '{} {:,}'.format(currency, int(float(order.total_amount)))
        short_id = 'MH-' + str(order.id)[:5].upper() + '-OX'

        # Build items rows for HTML
        items_rows = ''
        for item in order.items.all():
            snap = item.product_snapshot or {}
            title = snap.get('title', 'Product')
            price = int(float(snap.get('price', '0')))
            items_rows += (
                '<tr>'
                '<td style="padding:10px 0;border-bottom:1px solid #FFD9B8;color:#241912;font-size:14px;">'
                + title + ' &times; ' + str(item.quantity) +
                '</td>'
                '<td style="padding:10px 0;border-bottom:1px solid #FFD9B8;text-align:right;color:#964900;font-weight:700;font-size:14px;">'
                + currency + ' {:,}'.format(price) +
                '</td>'
                '</tr>'
            )

        subject = 'Order Confirmed - MarketHub ' + short_id
        text = 'Hello {},\n\nYour order {} is confirmed.\nTotal: {}\nDelivery to: {}\n\nThank you for shopping with MarketHub!\n\n- MarketHub Team'.format(name, short_id, total, address_str)

        html = """<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#FFF8F5;font-family:-apple-system,BlinkMacSystemFont,Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#FFF8F5;padding:48px 0;">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:20px;overflow:hidden;box-shadow:0 8px 32px rgba(150,73,0,0.12);">
        <tr>
          <td style="background:linear-gradient(135deg,#F57C00 0%,#964900 100%);padding:36px 48px;text-align:center;">
            <span style="color:#ffffff;font-size:24px;font-weight:800;letter-spacing:-0.5px;">MarketHub</span>
            <p style="color:rgba(255,255,255,0.85);margin:8px 0 0;font-size:12px;letter-spacing:1px;text-transform:uppercase;">Order Confirmation</p>
          </td>
        </tr>
        <tr>
          <td style="padding:48px 48px 32px;">
            <h2 style="color:#241912;margin:0 0 12px;font-size:22px;font-weight:700;text-align:center;">Order Placed Successfully!</h2>
            <p style="color:#5E5E5E;font-size:15px;line-height:1.7;margin:0 0 32px;text-align:center;">
              Hi <strong style="color:#964900;">""" + name + """</strong>,<br><br>
              Thank you for shopping with MarketHub! Your order has been confirmed and is being processed.
            </p>
            <div style="background:#FFF1EA;border-radius:12px;padding:16px 20px;margin-bottom:24px;">
              <p style="margin:0 0 4px;font-size:11px;color:#5E5E5E;letter-spacing:1px;text-transform:uppercase;">Reference Number</p>
              <p style="margin:0;font-size:20px;font-weight:800;color:#241912;">#""" + short_id + """</p>
            </div>
            <table width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:24px;">
              <tr>
                <td style="font-size:12px;color:#5E5E5E;text-transform:uppercase;letter-spacing:1px;padding-bottom:8px;font-weight:600;border-bottom:2px solid #FFD9B8;">Item</td>
                <td style="font-size:12px;color:#5E5E5E;text-transform:uppercase;letter-spacing:1px;padding-bottom:8px;font-weight:600;border-bottom:2px solid #FFD9B8;text-align:right;">Price</td>
              </tr>
              """ + items_rows + """
              <tr>
                <td style="padding-top:14px;font-size:16px;font-weight:800;color:#241912;">Total Paid</td>
                <td style="padding-top:14px;font-size:16px;font-weight:800;color:#964900;text-align:right;">""" + total + """</td>
              </tr>
            </table>
            <div style="background:#FFF8F5;border:1px solid #FFD9B8;border-radius:12px;padding:16px 20px;margin-bottom:24px;">
              <p style="margin:0 0 4px;font-size:11px;color:#5E5E5E;text-transform:uppercase;letter-spacing:1px;">Delivery Address</p>
              <p style="margin:0;font-size:14px;color:#241912;font-weight:600;">""" + address_str + """</p>
            </div>
            <p style="color:#B0B0B0;font-size:12px;margin:0;text-align:center;">Your invoice PDF is attached to this email.</p>
          </td>
        </tr>
        <tr>
          <td style="background:#FFF1E6;padding:24px 48px;text-align:center;border-top:1px solid #FFD9B8;">
            <p style="color:#964900;font-size:13px;font-weight:600;margin:0 0 4px;">MarketHub</p>
            <p style="color:#B0B0B0;font-size:11px;margin:0;">© 2026 MarketHub. All rights reserved.</p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""

        msg = EmailMultiAlternatives(subject, text, settings.SENDGRID_FROM_EMAIL, [buyer.email])
        msg.attach_alternative(html, 'text/html')

        # Attach invoice PDF
        try:
            from apps.payments.invoice_generator import create_invoice, build_invoice_pdf
            invoice = create_invoice(order)
            pdf_bytes = build_invoice_pdf(order)
            msg.attach('invoice_' + short_id + '.pdf', pdf_bytes, 'application/pdf')
            log.info('Invoice PDF attached for order ' + str(order_id))
        except Exception as inv_exc:
            log.warning('Invoice attach failed, sending without PDF: ' + str(inv_exc))

        msg.send()
        log.info('Order confirmation email sent for order ' + str(order_id))
    except Exception as exc:
        log.error('Order confirmation email failed for ' + str(order_id) + ': ' + str(exc))
        raise self.retry(exc=exc)
