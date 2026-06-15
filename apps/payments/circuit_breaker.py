"""
MarketHub Payment Circuit Breaker — Redis-backed, process-safe.
Unified interface: supports both get_breaker(service).call(fn)
and call_with_breaker(service, fn, *args, **kwargs).
States: closed -> open -> half-open -> closed
"""
import time
import logging

logger = logging.getLogger(__name__)

FAIL_MAX = 5
RESET_TIMEOUT = 60  # seconds


def _get_redis():
    """Lazy Redis client — initialised on first use."""
    from django.conf import settings
    import redis as redis_lib
    return redis_lib.Redis.from_url(settings.REDIS_URL, decode_responses=True)


def _key(service: str, part: str) -> str:
    return f'circuit:{service}:{part}'


def _get_state(service: str) -> str:
    try:
        r = _get_redis()
        state = r.get(_key(service, 'state')) or 'closed'
        if state == 'open':
            opened_at = float(r.get(_key(service, 'opened_at')) or 0)
            if time.time() - opened_at >= RESET_TIMEOUT:
                r.set(_key(service, 'state'), 'half-open')
                return 'half-open'
        return state
    except Exception as e:
        logger.warning(f'Circuit breaker Redis error (defaulting closed): {e}')
        return 'closed'


def _record_success(service: str):
    try:
        r = _get_redis()
        r.delete(_key(service, 'failures'))
        r.set(_key(service, 'state'), 'closed')
    except Exception as e:
        logger.warning(f'Circuit breaker record_success error: {e}')


def _record_failure(service: str):
    try:
        r = _get_redis()
        failures = r.incr(_key(service, 'failures'))
        r.expire(_key(service, 'failures'), RESET_TIMEOUT * 3)
        if failures >= FAIL_MAX:
            r.set(_key(service, 'state'), 'open')
            r.set(_key(service, 'opened_at'), time.time())
            logger.warning(f'Circuit OPEN for service: {service}')
    except Exception as e:
        logger.warning(f'Circuit breaker record_failure error: {e}')


class CircuitOpenError(Exception):
    pass


class _Breaker:
    """Object-oriented interface: get_breaker(service).call(fn)"""
    def __init__(self, service: str):
        self.service = service

    def call(self, fn, *args, **kwargs):
        state = _get_state(self.service)
        if state == 'open':
            raise CircuitOpenError(
                f'Circuit is OPEN for {self.service}. Try again later.'
            )
        try:
            result = fn(*args, **kwargs)
            _record_success(self.service)
            return result
        except CircuitOpenError:
            raise
        except Exception as exc:
            _record_failure(self.service)
            logger.error(f'Service {self.service} call failed: {exc}')
            raise


def get_breaker(service: str) -> _Breaker:
    """OOP interface used by stripe_adapter."""
    return _Breaker(service)


def call_with_breaker(service: str, fn, *args, **kwargs):
    """Functional interface used by paypal_adapter and logistics adapters."""
    return _Breaker(service).call(fn, *args, **kwargs)
