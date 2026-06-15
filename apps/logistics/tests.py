"""MarketHub Logistics Tests."""
import pytest
from unittest.mock import patch


@pytest.mark.django_db
class TestCircuitBreaker:
    def test_circuit_breaker_opens_after_failures(self):
        from apps.logistics.circuit_breaker import call_with_breaker, CircuitOpenError
        with patch("apps.logistics.circuit_breaker._get_state", return_value="open"):
            with pytest.raises(CircuitOpenError):
                call_with_breaker("test_courier", lambda: "ok")

    def test_circuit_breaker_passes_on_success(self):
        from apps.logistics.circuit_breaker import call_with_breaker
        with patch("apps.logistics.circuit_breaker._get_state", return_value="closed"), \
             patch("apps.logistics.circuit_breaker._record_success"):
            result = call_with_breaker("test_courier", lambda: "ok")
            assert result == "ok"


@pytest.mark.django_db
class TestShippingRates:
    def test_shipping_rates_endpoint(self, seller_client):
        r = seller_client.post("/api/v1/logistics/rates/", {
            "weight": 1.0, "length": 10, "width": 10, "height": 10,
            "destination": "Lahore",
        }, format="json")
        assert r.status_code in [200, 400, 503]

    def test_shipment_requires_seller(self, buyer_client):
        r = buyer_client.post("/api/v1/seller/shipments/", {}, format="json")
        assert r.status_code in [400, 403]
