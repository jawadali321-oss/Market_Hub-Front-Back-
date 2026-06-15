"""MarketHub Admin Panel Tests — complete."""
import pytest


@pytest.mark.django_db
class TestAdminPanel:
    def test_users_requires_admin(self, buyer_client):
        r = buyer_client.get('/api/v1/admin/users/')
        assert r.status_code == 403

    def test_seller_cannot_access_admin(self, seller_client):
        r = seller_client.get('/api/v1/admin/users/')
        assert r.status_code == 403

    def test_list_users(self, admin_client, user_buyer, user_seller):
        r = admin_client.get('/api/v1/admin/users/')
        assert r.status_code == 200
        assert r.data['success'] is True

    def test_analytics(self, admin_client):
        r = admin_client.get('/api/v1/admin/analytics/')
        assert r.status_code == 200
        data = r.data.get('data', {})
        assert 'total_gmv' in data

    def test_kyc_queue(self, admin_client):
        r = admin_client.get('/api/v1/admin/kyc/')
        assert r.status_code == 200

    def test_disputes_list(self, admin_client):
        r = admin_client.get('/api/v1/admin/disputes/')
        assert r.status_code == 200

    def test_banners_list(self, admin_client):
        r = admin_client.get('/api/v1/admin/banners/')
        assert r.status_code == 200

    def test_commission_config(self, admin_client):
        r = admin_client.get('/api/v1/admin/commission/')
        assert r.status_code == 200
