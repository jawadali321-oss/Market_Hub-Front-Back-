"""
Circuit Breaker for external courier API calls.
States: closed (normal) -> open (failing) -> half-open (testing recovery).
FIX 16: Redis client initialized lazily to avoid crash if Redis is down at startup.
"""
import time
import logging

logger = logging.getLogger(__name__)

FAIL_MAX = 5
RESET_TIMEOUT = 60


def _get_redis():
    """Lazy Redis client — initialised on first use, not at module import."""
    from django.conf import settings
    import redis as redis_lib
    return redis_lib.Redis.from_url(settings.REDIS_URL, decode_responses=True)


def _key(courier: str, part: str) -> str:
    return f'circuit:{courier}:{part}'


def _get_state(courier: str) -> str:
    try:
        r = _get_redis()
        state = r.get(_key(courier, 'state')) or 'closed'
        if state == 'open':
            opened_at = float(r.get(_key(courier, 'opened_at')) or 0)
            if time.time() - opened_at >= RESET_TIMEOUT:
                r.set(_key(courier, 'state'), 'half-open')
                return 'half-open'
        return state
    except Exception as e:
        logger.warning(f'Circuit breaker Redis error (defaulting to closed): {e}')
        return 'closed'


def _record_success(courier: str):
    try:
        r = _get_redis()
        r.delete(_key(courier, 'failures'))
        r.set(_key(courier, 'state'), 'closed')
    except Exception as e:
        logger.warning(f'Circuit breaker record_success Redis error: {e}')


def _record_failure(courier: str):
    try:
        r = _get_redis()
        failures = r.incr(_key(courier, 'failures'))
        r.expire(_key(courier, 'failures'), RESET_TIMEOUT * 3)
        if failures >= FAIL_MAX:
            r.set(_key(courier, 'state'), 'open')
            r.set(_key(courier, 'opened_at'), time.time())
            logger.warning(f'Circuit OPEN for courier: {courier}')
    except Exception as e:
        logger.warning(f'Circuit breaker record_failure Redis error: {e}')


class CircuitOpenError(Exception):
    pass


def call_with_breaker(courier: str, fn, *args, **kwargs):
    state = _get_state(courier)
    if state == 'open':
        raise CircuitOpenError(f'Circuit is OPEN for courier {courier}. Try again later.')
    try:
        result = fn(*args, **kwargs)
        _record_success(courier)
        return result
    except CircuitOpenError:
        raise
    except Exception as exc:
        _record_failure(courier)
        logger.error(f'Courier {courier} call failed: {exc}')
        raise
