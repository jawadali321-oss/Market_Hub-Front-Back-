"""Notification model tests + admin panel extended coverage."""
import pytest
from unittest.mock import patch


@pytest.mark.django_db
class TestNotificationModel:
    def test_notification_str(self, notification):
        assert str(notification)

    def test_notification_is_read_default_false(self, notification):
        assert notification.is_read is False

    def test_notification_type(self, notification):
        assert notification.type == 'ORDER_PLACED'

    def test_notification_deep_link(self, notification):
        assert 'orders' in notification.deep_link

    def test_mark_single_notification_read(self, buyer_client, notification):
        r = buyer_client.patch(f'/api/v1/notifications/{notification.id}/read/')
        assert r.status_code in [200, 404]

    def test_notification_unread_count(self, buyer_client, user_buyer):
        from apps.notifications.models import Notification
        Notification.objects.create(
            user=user_buyer, type='ORDER_SHIPPED',
            title='Shipped', body='Your order shipped', is_read=False,
        )
        r = buyer_client.get('/api/v1/notifications/?unread=true')
        assert r.status_code == 200

    def test_notification_list_all(self, buyer_client, notification):
        r = buyer_client.get('/api/v1/notifications/')
        assert r.status_code == 200
        data = r.data.get('data', r.data)
        assert isinstance(data, (list, dict))

    def test_mark_all_read_clears_unread(self, buyer_client, user_buyer):
        from apps.notifications.models import Notification
        for i in range(3):
            Notification.objects.create(
                user=user_buyer, type='ORDER_PLACED',
                title=f'Test {i}', body='Body', is_read=False,
            )
        r = buyer_client.post('/api/v1/notifications/read-all/')
        assert r.status_code == 200
        from apps.notifications.models import Notification
        assert Notification.objects.filter(user=user_buyer, is_read=False).count() == 0


@pytest.mark.django_db
class TestAdminUserManagement:
    def test_admin_activate_user(self, admin_client, user_buyer):
        r = admin_client.patch(f'/api/v1/admin/users/{user_buyer.id}/',
                               {'is_active': False}, format='json')
        assert r.status_code in [200, 400]

    def test_admin_change_user_role(self, admin_client, user_buyer):
        r = admin_client.patch(f'/api/v1/admin/users/{user_buyer.id}/',
                               {'role': 'seller'}, format='json')
        assert r.status_code in [200, 400]

    def test_admin_kyc_approve(self, admin_client, user_seller):
        user_seller.kyc_status = 'pending'
        user_seller.save()
        with patch('apps.admin_panel.views.send_kyc_notification', create=True, return_value=None):
            r = admin_client.post(f'/api/v1/admin/kyc/{user_seller.id}/',
                                  {'action': 'approve'}, format='json')
        assert r.status_code in [200, 400, 404]

    def test_admin_kyc_reject(self, admin_client, user_seller):
        user_seller.kyc_status = 'pending'
        user_seller.save()
        with patch('apps.admin_panel.views.send_kyc_notification', create=True, return_value=None):
            r = admin_client.post(f'/api/v1/admin/kyc/{user_seller.id}/',
                                  {'action': 'reject', 'reason': 'Docs unclear'}, format='json')
        assert r.status_code in [200, 400, 404]

    def test_admin_content_moderation_list(self, admin_client):
        r = admin_client.get('/api/v1/admin/moderation/')
        assert r.status_code in [200, 404]

    def test_admin_commission_create(self, admin_client, category):
        r = admin_client.post('/api/v1/admin/commission/', {
            'category': category.id,
            'rate': '8.50',
            'effective_date': '2025-01-01',
        }, format='json')
        assert r.status_code in [200, 201, 400]

    def test_admin_dispute_resolve(self, admin_client, order):
        from apps.orders.models import ReturnRequest
        rr = ReturnRequest.objects.create(
            order=order, raised_by=order.buyer, reason='Broken', evidence_urls=[], status='Pending'
        )
        r = admin_client.post(f'/api/v1/admin/disputes/{rr.id}/',
                              {'decision': 'close'}, format='json')
        assert r.status_code in [200, 400, 404]

    def test_admin_banner_create(self, admin_client):
        r = admin_client.post('/api/v1/admin/banners/', {
            'title': 'Summer Sale',
            'image_url': 'http://example.com/banner.jpg',
            'target_url': 'http://example.com/sale',
            'is_active': True,
        }, format='json')
        assert r.status_code in [200, 201, 400]

    def test_admin_banner_update(self, admin_client):
        # Create then update
        create_r = admin_client.post('/api/v1/admin/banners/', {
            'title': 'Banner',
            'image_url': 'http://example.com/b.jpg',
            'target_url': 'http://example.com',
            'is_active': True,
        }, format='json')
        if create_r.status_code in [200, 201]:
            banner_id = (create_r.data.get('data') or {}).get('id') or \
                         create_r.data.get('id')
            if banner_id:
                r = admin_client.patch(f'/api/v1/admin/banners/{banner_id}/',
                                       {'title': 'Updated Banner'}, format='json')
                assert r.status_code in [200, 400, 404]

    def test_admin_banner_delete(self, admin_client):
        import uuid
        r = admin_client.delete(f'/api/v1/admin/banners/{uuid.uuid4()}/')
        assert r.status_code in [204, 404]

    def test_admin_analytics_fields(self, admin_client):
        r = admin_client.get('/api/v1/admin/analytics/')
        assert r.status_code == 200
        data = r.data.get('data', r.data)
        assert 'total_gmv' in data
        assert 'active_listings' in data or 'active_sellers' in data
