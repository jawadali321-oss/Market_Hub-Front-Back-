"""SendGrid email service for transactional emails."""
import logging
from django.conf import settings

logger = logging.getLogger(__name__)

TEMPLATES = {
    'order_placed':      'd-order_placed',
    'order_shipped':     'd-order_shipped',
    'order_delivered':   'd-order_delivered',
    'order_cancelled':   'd-order_cancelled',
    'refund_processed':  'd-refund_processed',
    'kyc_approved':      'd-kyc_approved',
    'kyc_rejected':      'd-kyc_rejected',
    'payout_processed':  'd-payout_processed',
    'invoice':           'd-invoice',
}


def send_email(to_email: str, subject: str, body: str,
               template_key: str = None, template_data: dict = None) -> bool:
    """Send a transactional email via SendGrid."""
    try:
        from sendgrid import SendGridAPIClient
        from sendgrid.helpers.mail import Mail
        sg = SendGridAPIClient(api_key=settings.SENDGRID_API_KEY)
        if template_key and template_key in TEMPLATES:
            message = Mail(from_email=settings.SENDGRID_FROM_EMAIL, to_emails=to_email)
            message.template_id = TEMPLATES[template_key]
            if template_data:
                message.dynamic_template_data = template_data
        else:
            message = Mail(
                from_email=settings.SENDGRID_FROM_EMAIL,
                to_emails=to_email,
                subject=subject,
                plain_text_content=body,
            )
        response = sg.send(message)
        logger.info(f'Email sent to {to_email}: {response.status_code}')
        return response.status_code in (200, 201, 202)
    except Exception as e:
        logger.error(f'SendGrid error sending to {to_email}: {e}')
        return False


def send_invoice_email(order, invoice) -> bool:
    """Send invoice PDF link to buyer."""
    return send_email(
        to_email=order.buyer.email,
        subject=f'Your MarketHub Invoice #{invoice.invoice_number}',
        body=f'Thank you for your order. Invoice: {invoice.pdf_url}',
        template_key='invoice',
        template_data={
            'invoice_number': invoice.invoice_number,
            'pdf_url': invoice.pdf_url,
            'order_id': str(order.id),
            'total': str(order.total_amount),
            'currency': order.currency,
        },
    )
