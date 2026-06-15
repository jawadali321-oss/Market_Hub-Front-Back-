"""Abstract base class for all courier adapters."""
from abc import ABC, abstractmethod


class CourierAdapter(ABC):
    """
    All adapters return normalized dicts:
      create_shipment / get_rates / track -> {success, ..., error}
    """

    @abstractmethod
    def create_shipment(self, order, warehouse_address: dict) -> dict:
        """
        Returns:
          {success: bool, tracking_number: str, waybill_url: str,
           label_url: str, estimated_delivery: date|None, error: str}
        """

    @abstractmethod
    def get_rates(self, origin: dict, destination: dict, package: dict) -> dict:
        """
        Returns:
          {success: bool, rates: [{courier, rate, currency, eta_days}], error: str}
        """

    @abstractmethod
    def track(self, tracking_number: str) -> dict:
        """
        Returns:
          {success: bool, status: str, location: str,
           estimated_delivery: date|None, events: list, error: str}
        """

    @abstractmethod
    def schedule_pickup(self, shipment_id: str, pickup_date: str) -> dict:
        """
        Returns:
          {success: bool, confirmation_id: str, error: str}
        """
