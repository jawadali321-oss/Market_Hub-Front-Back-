"""
MarketHub Custom Middleware:
1. RequestSigningMiddleware - HMAC-SHA256 signature verification
2. RequestLoggingMiddleware - structured JSON request logging
"""
import hashlib
import hmac
import json
import logging
import time

from django.conf import settings
from django.http import JsonResponse

logger = logging.getLogger(__name__)


class RequestSigningMiddleware:
    """
    Validates HMAC-SHA256 signed requests.
    Clients must include:
      X-Signature: HMAC-SHA256(secret, method+path+timestamp+body)
      X-Timestamp: Unix timestamp (must be within 5 minutes of server time)
    Only enforced in production (REQUEST_SIGNING_ENABLED=True).
    """

    EXCLUDED_PATHS = [
        '/api/health/',
        '/api/docs/',
        '/api/schema/',
        '/metrics',
        '/admin/',
        '/api/v1/payments/webhook/',  # webhooks have own signature verification
    ]

    def __init__(self, get_response):
        self.get_response = get_response
        self.enabled = getattr(settings, 'REQUEST_SIGNING_ENABLED', False)
        self.secret = getattr(settings, 'REQUEST_SIGNING_SECRET', '').encode()

    def __call__(self, request):
        if self.enabled and not self._is_excluded(request.path):
            error = self._verify_signature(request)
            if error:
                return JsonResponse(
                    {'success': False, 'data': None, 'error': error, 'pagination': None},
                    status=401,
                )
        return self.get_response(request)

    def _is_excluded(self, path):
        for excluded in self.EXCLUDED_PATHS:
            if path.startswith(excluded):
                return True
        return False

    def _verify_signature(self, request):
        signature = request.META.get('HTTP_X_SIGNATURE', '')
        timestamp = request.META.get('HTTP_X_TIMESTAMP', '')

        if not signature or not timestamp:
            # FIX 9: Headers missing — reject instead of silently passing through
            # Only enforce when signing is enabled (REQUEST_SIGNING_ENABLED=True in prod)
            return 'Missing X-Signature or X-Timestamp headers'

        try:
            ts = int(timestamp)
            drift = abs(time.time() - ts)
            if drift > 300:  # 5 minutes
                return 'Request timestamp expired (drift > 5 minutes)'
        except (ValueError, TypeError):
            return 'Invalid X-Timestamp header'

        body = request.body.decode('utf-8', errors='replace')
        message = f"{request.method}{request.path}{timestamp}{body}"
        expected = hmac.new(self.secret, message.encode(), hashlib.sha256).hexdigest()

        if not hmac.compare_digest(expected, signature):
            return 'Invalid request signature'

        return None


class RequestLoggingMiddleware:
    """Logs all requests with timing info in JSON format."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start_time = time.time()
        response = self.get_response(request)
        duration_ms = round((time.time() - start_time) * 1000, 2)

        # Skip health checks and metrics to avoid log spam
        if request.path not in ('/api/health/', '/metrics'):
            logger.info(
                'HTTP request',
                extra={
                    'method': request.method,
                    'path': request.path,
                    'status_code': response.status_code,
                    'duration_ms': duration_ms,
                    'user_id': request.user.id if hasattr(request, 'user') and request.user.is_authenticated else None,
                    'ip': self._get_client_ip(request),
                }
            )
        return response

    def _get_client_ip(self, request):
        x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded:
            return x_forwarded.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR', '')
