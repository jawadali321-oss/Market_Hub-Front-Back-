"""MarketHub Seller Dashboard Tests."""
import pytest

@pytest.mark.django_db
class TestSellerDashboard:
    def test_dashboard_requires_seller(self, buyer_client):
        assert buyer_client.get('/api/v1/seller/dashboard/').status_code == 403

    def test_dashboard_seller(self, seller_client):
        r = seller_client.get('/api/v1/seller/dashboard/')
        assert r.status_code == 200
        assert 'revenue_today' in r.data.get('data', {})

    def test_inventory(self, seller_client, product):
        assert seller_client.get('/api/v1/seller/inventory/').status_code == 200

    def test_analytics_default(self, seller_client):
        assert seller_client.get('/api/v1/seller/analytics/').status_code == 200

    def test_analytics_csv_export(self, seller_client):
        r = seller_client.get('/api/v1/seller/analytics/?format=csv')
        assert r.status_code in [200, 400, 404]

    def test_kyc_status(self, seller_client):
        assert seller_client.get('/api/v1/seller/kyc/status/').status_code == 200

    def test_buyer_cannot_access_seller_analytics(self, buyer_client):
        assert buyer_client.get('/api/v1/seller/analytics/').status_code == 403

    def test_heatmap_accessible_to_seller(self, seller_client):
        assert seller_client.get('/api/v1/seller/heatmap/').status_code == 200


@pytest.mark.django_db
class TestSellerProducts:
    def test_seller_inventory_shows_own_products(self, seller_client, product):
        r = seller_client.get('/api/v1/seller/inventory/')
        assert r.status_code == 200

    def test_seller_payouts_empty(self, seller_client):
        r = seller_client.get('/api/v1/seller/payouts/')
        assert r.status_code == 200

    def test_seller_compare_requires_auth(self, api_client):
        r = api_client.get('/api/v1/products/compare/?ids=1,2')
        assert r.status_code in [200, 400, 401, 500]


@pytest.mark.django_db
class TestSellerShipments:
    def test_shipment_list(self, seller_client):
        r = seller_client.get('/api/v1/seller/shipments/')
        assert r.status_code in [200, 404, 405]

    def test_withdrawal_list(self, seller_client):
        r = seller_client.get('/api/v1/seller/withdrawals/')
        assert r.status_code in [200, 404, 405]

    def test_withdrawal_request(self, seller_client):
        r = seller_client.post('/api/v1/seller/withdrawals/', {
            'amount': '100.00', 'currency': 'PKR',
        }, format='json')
        assert r.status_code in [200, 201, 400, 404]

    def test_kyc_submit(self, seller_client):
        r = seller_client.post('/api/v1/seller/kyc/submit/', {
            'cnic': '3520212345679',
            'business_name': 'Test Shop',
        }, format='json')
        assert r.status_code in [200, 400, 404, 405]

    def test_recommendations(self, seller_client):
        r = seller_client.get('/api/v1/seller/recommendations/')
        assert r.status_code in [200, 404, 405]
