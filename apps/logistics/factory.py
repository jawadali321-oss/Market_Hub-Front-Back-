"""Returns the correct CourierAdapter instance for a given courier name."""
from apps.logistics.adapters import TCSAdapter, LeopardsAdapter, FedExAdapter
from apps.logistics.adapters.base import CourierAdapter

_ADAPTERS = {
    'tcs': TCSAdapter,
    'leopards': LeopardsAdapter,
    'fedex': FedExAdapter,
}


def get_adapter(courier: str) -> CourierAdapter:
    cls = _ADAPTERS.get(courier)
    if not cls:
        raise ValueError(f'Unknown courier: {courier}. Choose from: {list(_ADAPTERS.keys())}')
    return cls()
