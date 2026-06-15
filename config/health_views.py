"""
MarketHub Health Check Views.
GET /api/health/ -> {db: ok, redis: ok, s3: ok}
GET /metrics     -> Prometheus metrics
"""
import logging
from django.db import connection
from django.core.cache import cache
from django.http import JsonResponse, HttpResponse
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST, Counter, Histogram
import boto3
from django.conf import settings

logger = logging.getLogger(__name__)

# Prometheus metrics
REQUEST_COUNT = Counter(
    'markethub_http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)
REQUEST_LATENCY = Histogram(
    'markethub_http_request_duration_seconds',
    'HTTP request latency',
    ['method', 'endpoint']
)


def health_check(request):
    """
    Returns health status of all critical dependencies.
    Used by Docker/Kubernetes health checks.
    """
    status = {}
    http_status = 200

    # Check PostgreSQL
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        status['db'] = 'ok'
    except Exception as e:
        logger.error(f'DB health check failed: {e}')
        status['db'] = 'error'
        http_status = 503

    # Check Redis
    try:
        cache.set('health_check', 'ok', timeout=10)
        val = cache.get('health_check')
        status['redis'] = 'ok' if val == 'ok' else 'error'
    except Exception as e:
        logger.error(f'Redis health check failed: {e}')
        status['redis'] = 'error'
        http_status = 503

    # Check S3 (only if configured)
    if settings.AWS_ACCESS_KEY_ID:
        try:
            s3 = boto3.client(
                's3',
                aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_S3_REGION_NAME,
            )
            s3.head_bucket(Bucket=settings.AWS_STORAGE_BUCKET_NAME)
            status['s3'] = 'ok'
        except Exception as e:
            logger.error(f'S3 health check failed: {e}')
            status['s3'] = 'error'
            http_status = 503
    else:
        status['s3'] = 'not_configured'

    return JsonResponse(status, status=http_status)


def readiness_check(request):
    """Kubernetes readiness probe - only checks DB."""
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        return JsonResponse({'status': 'ready'})
    except Exception:
        return JsonResponse({'status': 'not_ready'}, status=503)


def metrics_view(request):
    """Prometheus metrics endpoint — internal only."""
    allowed = getattr(__import__('django.conf', fromlist=['settings']).settings, 'METRICS_ALLOWED_HOSTS', ['127.0.0.1', 'localhost'])
    ip = request.META.get('HTTP_X_FORWARDED_FOR', request.META.get('REMOTE_ADDR', ''))
    if ip.split(',')[0].strip() not in allowed:
        from django.http import HttpResponseForbidden
        return HttpResponseForbidden('Forbidden')
    return HttpResponse(
        generate_latest(),
        content_type=CONTENT_TYPE_LATEST,
    )
