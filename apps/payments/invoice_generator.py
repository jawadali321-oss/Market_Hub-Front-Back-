"""
MarketHub Invoice Generator.
ReportLab PDF invoice with MarketHub branding, uploaded to S3.
"""
import io
import logging
from decimal import Decimal

import boto3
from django.conf import settings
from django.db import transaction
from django.utils import timezone

logger = logging.getLogger(__name__)


def generate_invoice_number(year: int) -> str:
    """Atomically generate sequential invoice number INV-YYYY-NNNNN."""
    from .models import InvoiceCounter
    with transaction.atomic():
        counter, _ = InvoiceCounter.objects.select_for_update().get_or_create(
            year=year, defaults={'last_number': 0}
        )
        counter.last_number += 1
        counter.save(update_fields=['last_number'])
        return f'INV-{year}-{counter.last_number:05d}'


def build_invoice_pdf(order) -> bytes:
    """Build a PDF invoice using ReportLab and return bytes."""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer
        from reportlab.platypus import HRFlowable
        from reportlab.lib.enums import TA_RIGHT, TA_CENTER, TA_LEFT
    except ImportError:
        raise RuntimeError("reportlab not installed")

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=20*mm, bottomMargin=20*mm,
                             leftMargin=20*mm, rightMargin=20*mm)

    styles = getSampleStyleSheet()
    PRIMARY = colors.HexColor('#1A3C5E')
    ACCENT = colors.HexColor('#0F7CC1')
    LIGHT_GRAY = colors.HexColor('#F5F7FA')

    title_style = ParagraphStyle('Title', parent=styles['Heading1'],
                                  textColor=PRIMARY, fontSize=24, spaceAfter=4)
    header_style = ParagraphStyle('Header', parent=styles['Normal'],
                                   textColor=colors.white, fontSize=10)
    normal = styles['Normal']
    small = ParagraphStyle('Small', parent=styles['Normal'], fontSize=9, textColor=colors.gray)
    right_style = ParagraphStyle('Right', parent=styles['Normal'], alignment=TA_RIGHT)

    story = []

    # Header
    story.append(Paragraph('MarketHub', title_style))
    story.append(Paragraph('marketplace platform', small))
    story.append(HRFlowable(width='100%', thickness=2, color=ACCENT, spaceAfter=10))

    # Invoice info
    now = timezone.now()
    inv_number = getattr(order, '_invoice_number', 'N/A')
    info_data = [
        ['INVOICE', ''],
        [f'Invoice #: {inv_number}', f'Date: {now.strftime("%d %b %Y")}'],
        [f'Order #: {str(order.id)[:8]}...', f'Status: {order.status.upper()}'],
    ]
    info_table = Table(info_data, colWidths=[90*mm, 80*mm])
    info_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (0, 0), 16),
        ('TEXTCOLOR', (0, 0), (0, 0), PRIMARY),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 10*mm))

    # Buyer / Seller info
    buyer = order.buyer
    addr = order.shipping_address
    billing_data = [
        ['Bill To:', 'Ship To:'],
        [buyer.email, addr.get('street', '')],
        [buyer.display_name or '', f"{addr.get('city', '')}, {addr.get('country', '')}"],
        ['', addr.get('postal_code', '')],
    ]
    billing_table = Table(billing_data, colWidths=[85*mm, 85*mm])
    billing_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('BACKGROUND', (0, 0), (-1, 0), LIGHT_GRAY),
        ('TEXTCOLOR', (0, 0), (-1, 0), PRIMARY),
    ]))
    story.append(billing_table)
    story.append(Spacer(1, 8*mm))

    # Items table
    item_rows = [['Product', 'SKU', 'Qty', 'Unit Price', 'Subtotal']]
    for item in order.items.all():
        snapshot = item.product_snapshot
        item_rows.append([
            snapshot.get('title', item.product.title)[:50],
            snapshot.get('sku', '-'),
            str(item.quantity),
            f"{order.currency} {item.unit_price:,.2f}",
            f"{order.currency} {item.subtotal:,.2f}",
        ])

    items_table = Table(item_rows, colWidths=[75*mm, 25*mm, 15*mm, 30*mm, 30*mm])
    items_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), PRIMARY),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, LIGHT_GRAY]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#D0D7DE')),
        ('ALIGN', (2, 0), (-1, -1), 'RIGHT'),
        ('PADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(items_table)
    story.append(Spacer(1, 6*mm))

    # Totals
    totals_data = [
        ['', 'Subtotal:', f"{order.currency} {order.subtotal:,.2f}"],
        ['', 'Shipping:', f"{order.currency} {order.shipping_cost:,.2f}"],
        ['', 'Discount:', f"- {order.currency} {order.discount_amount:,.2f}"],
        ['', 'Tax:', f"{order.currency} {order.tax_amount:,.2f}"],
        ['', 'TOTAL:', f"{order.currency} {order.total_amount:,.2f}"],
    ]
    totals_table = Table(totals_data, colWidths=[75*mm, 60*mm, 40*mm])
    totals_table.setStyle(TableStyle([
        ('FONTNAME', (1, 4), (2, 4), 'Helvetica-Bold'),
        ('FONTSIZE', (1, 4), (2, 4), 12),
        ('TEXTCOLOR', (1, 4), (2, 4), PRIMARY),
        ('BACKGROUND', (1, 4), (2, 4), LIGHT_GRAY),
        ('ALIGN', (1, 0), (2, -1), 'RIGHT'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('GRID', (1, 0), (-1, -1), 0.5, colors.HexColor('#D0D7DE')),
        ('PADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(totals_table)
    story.append(Spacer(1, 10*mm))
    story.append(HRFlowable(width='100%', thickness=1, color=ACCENT))
    story.append(Paragraph('Thank you for shopping with MarketHub.', small))

    doc.build(story)
    return buffer.getvalue()


def upload_invoice_to_s3(invoice_number: str, pdf_bytes: bytes) -> str:
    """Save invoice PDF locally in dev (no S3 required)."""
    import os
    invoice_dir = os.path.join(settings.MEDIA_ROOT, 'invoices')
    os.makedirs(invoice_dir, exist_ok=True)
    local_path = os.path.join(invoice_dir, f'{invoice_number}.pdf')
    with open(local_path, 'wb') as f:
        f.write(pdf_bytes)
    return f'{settings.MEDIA_URL}invoices/{invoice_number}.pdf'


def create_invoice(order) -> 'Invoice':
    """Full invoice creation flow: number -> PDF -> S3 -> Invoice model."""
    from .models import Invoice
    year = timezone.now().year

    # Check if already exists
    try:
        return order.invoice
    except Exception:
        pass

    inv_number = generate_invoice_number(year)
    order._invoice_number = inv_number

    pdf_bytes = build_invoice_pdf(order)
    pdf_url = upload_invoice_to_s3(inv_number, pdf_bytes)

    invoice = Invoice.objects.create(
        order=order,
        invoice_number=inv_number,
        pdf_url=pdf_url,
    )
    logger.info(f'Invoice {inv_number} created for order {order.id}')
    return invoice
