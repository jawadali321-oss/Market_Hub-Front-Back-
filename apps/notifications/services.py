"""
NotificationService: creates in-app Notification and dispatches
push + email via Celery tasks.
"""
import logging
from .models import Notification

logger = logging.getLogger(__name__)

EVENT_CONFIG = {
    'ORDER_PLACED':        {'title': 'Order Placed',          'body_tpl': 'Thanks for your order! We are packing it up and will notify you once it ships.',            'email_tpl': 'order_placed',     'deep_link_tpl': 'markethub://orders/{order_id}'},
    'ORDER_CONFIRMED':     {'title': 'Order Confirmed',       'body_tpl': 'Your order has been accepted by the seller. We will send an update once it is dispatched.',  'email_tpl': None,               'deep_link_tpl': 'markethub://orders/{order_id}'},
    'ORDER_SHIPPED':       {'title': 'Order Shipped',         'body_tpl': 'Your order is on its way! Track your shipment for live updates.',                            'email_tpl': 'order_shipped',    'deep_link_tpl': 'markethub://orders/{order_id}/track'},
    'ORDER_DELIVERED':     {'title': 'Order Delivered',       'body_tpl': 'Your order has been delivered. We hope you love your purchase!',                             'email_tpl': 'order_delivered',  'deep_link_tpl': 'markethub://orders/{order_id}'},
    'ORDER_CANCELLED':     {'title': 'Order Cancelled',       'body_tpl': 'Your order has been cancelled. If you need help, please contact our support team.',          'email_tpl': 'order_cancelled',  'deep_link_tpl': 'markethub://orders/{order_id}'},
    'RETURN_REQUESTED':    {'title': 'Return Initiated',      'body_tpl': 'Your return request has been submitted. We will process it and keep you updated.',           'email_tpl': None,               'deep_link_tpl': 'markethub://orders/{order_id}'},
    'REFUND_PROCESSED':    {'title': 'Refund Processed',      'body_tpl': 'Your refund has been processed successfully and will reflect in your account shortly.',      'email_tpl': 'refund_processed', 'deep_link_tpl': 'markethub://orders/{order_id}'},
    'LOW_STOCK_ALERT':     {'title': 'Low Stock Alert',       'body_tpl': '"{product_title}" is running low with only {stock} units left. Restock now.',                'email_tpl': None,               'deep_link_tpl': 'markethub://seller/inventory'},
    'PAYOUT_PROCESSED':    {'title': 'Payout Sent',           'body_tpl': 'Your payout of {amount} {currency} has been sent and is on its way to your account.',       'email_tpl': 'payout_processed', 'deep_link_tpl': 'markethub://seller/payouts'},
    'KYC_APPROVED':        {'title': 'KYC Verified',          'body_tpl': 'Your identity has been verified. You can now start listing and selling on MarketHub.',       'email_tpl': 'kyc_approved',     'deep_link_tpl': 'markethub://seller/kyc/status'},
    'KYC_REJECTED':        {'title': 'KYC Not Approved',      'body_tpl': 'Your KYC could not be verified. Reason: {reason}. Please review and resubmit.',             'email_tpl': 'kyc_rejected',     'deep_link_tpl': 'markethub://seller/kyc/status'},
    'REVIEW_REPLY':        {'title': 'New Reply on Your Review','body_tpl': 'The seller has replied to your review on "{product_title}". Tap to see their response.',   'email_tpl': None,               'deep_link_tpl': 'markethub://products/{product_id}/reviews'},
    'PROMO_ANNOUNCEMENT':  {'title': 'Exclusive Offer',       'body_tpl': '{promo_message}',                                                                            'email_tpl': None,               'deep_link_tpl': 'markethub://home'},
}


def send_notification(user_id: str, event_type: str, context: dict = None) -> None:
    """Create in-app Notification and dispatch async push + email."""
    from apps.notifications.tasks import deliver_notification
    ctx = context or {}
    config = EVENT_CONFIG.get(event_type, {
        'title': event_type, 'body_tpl': str(ctx),
        'email_tpl': None, 'deep_link_tpl': '',
    })
    try:
        body = config['body_tpl'].format(**ctx)
    except KeyError:
        body = config['body_tpl']
    try:
        deep_link = config['deep_link_tpl'].format(**ctx)
    except KeyError:
        deep_link = ''
    try:
        image_url = ctx.get('image_url', '') if event_type in {'PROMO_ANNOUNCEMENT', 'REVIEW_REPLY'} else ''
        notification = Notification.objects.create(
            user_id=user_id,
            type=event_type,
            title=config['title'],
            body=body,
            deep_link=deep_link,
            image_url=image_url,
            metadata=ctx,
        )
        deliver_notification.delay(str(notification.id), config.get('email_tpl'))
    except Exception as e:
        logger.error(f'send_notification error user={user_id} event={event_type}: {e}')
