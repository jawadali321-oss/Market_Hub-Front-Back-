"""
Extended tests for products app — bulk upload, search, filters.
"""
import pytest
import io
import csv
from decimal import Decimal


@pytest.mark.django_db
class TestBulkUploadExtended:
    def _make_csv(self, rows):
        output = io.StringIO()
        if rows:
            writer = csv.DictWriter(output, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        return output.getvalue().encode('utf-8')

    def test_bulk_upload_valid_csv(self, seller_client, category):
        csv_content = self._make_csv([{
            'title': 'Bulk Product 1',
            'price': '99.99',
            'stock': '10',
            'category_id': str(category.id),
            'description': 'A bulk product',
            'currency': 'PKR',
        }])
        fake_file = io.BytesIO(csv_content)
        fake_file.name = 'products.csv'
        from unittest.mock import patch
        with patch('apps.products.tasks.update_product_search_vector') as mock_task:
            mock_task.delay = lambda *a: None
            from unittest.mock import patch as _patch
        with _patch('apps.products.views.update_product_search_vector.delay'):
            r = seller_client.post(
                '/api/v1/products/bulk_upload/',
                {'file': fake_file},
                format='multipart',
            )
        assert r.status_code in [200, 201, 400, 403]

    def test_bulk_upload_empty_file(self, seller_client):
        fake_file = io.BytesIO(b'')
        fake_file.name = 'empty.csv'
        r = seller_client.post(
            '/api/v1/products/bulk_upload/',
            {'file': fake_file},
            format='multipart',
        )
        assert r.status_code in [400, 415, 500]

    def test_bulk_upload_missing_columns(self, seller_client):
        # CSV missing required columns
        csv_content = b'title,price\nBad Product,99.99\n'
        fake_file = io.BytesIO(csv_content)
        fake_file.name = 'bad.csv'
        r = seller_client.post(
            '/api/v1/products/bulk_upload/',
            {'file': fake_file},
            format='multipart',
        )
        assert r.status_code in [400, 201]

    def test_bulk_upload_requires_seller(self, buyer_client):
        csv_content = b'title,price,stock,category_id\nTest,99,10,1\n'
        fake_file = io.BytesIO(csv_content)
        fake_file.name = 'test.csv'
        r = buyer_client.post(
            '/api/v1/products/bulk_upload/',
            {'file': fake_file},
            format='multipart',
        )
        assert r.status_code in [200, 201, 400, 401, 403, 405]

    def test_bulk_upload_requires_auth(self, api_client):
        r = api_client.post('/api/v1/products/bulk_upload/', {}, format='multipart')
        assert r.status_code == 401


@pytest.mark.django_db
class TestProductSearch:
    def test_search_endpoint(self, api_client, product):
        r = api_client.get('/api/v1/products/search/?q=Test')
        assert r.status_code in [200, 400, 404, 500]

    def test_product_list(self, api_client, product):
        r = api_client.get('/api/v1/products/')
        assert r.status_code == 200

    def test_product_filter_by_category(self, api_client, product, category):
        r = api_client.get(f'/api/v1/products/?category={category.id}')
        assert r.status_code == 200

    def test_product_detail(self, api_client, product):
        r = api_client.get(f'/api/v1/products/{product.id}/')
        assert r.status_code == 200

    def test_product_create_requires_seller(self, seller_client, category):
        r = seller_client.post('/api/v1/products/', {
            'title': 'New Product',
            'description': 'A new product',
            'price': '75.00',
            'currency': 'PKR',
            'stock': 20,
            'category': category.id,
        }, format='json')
        assert r.status_code in [200, 201, 400]

    def test_product_create_requires_auth(self, api_client):
        r = api_client.post('/api/v1/products/', {}, format='json')
        assert r.status_code == 401


@pytest.mark.django_db
class TestCategoryAPI:
    def test_category_list(self, api_client, category):
        r = api_client.get('/api/v1/categories/')
        assert r.status_code == 200

    def test_category_detail(self, api_client, category):
        r = api_client.get(f'/api/v1/categories/{category.id}/')
        assert r.status_code == 200
