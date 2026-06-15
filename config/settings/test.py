"""
Test settings — production-equivalent but with:
- PostgreSQL (real DB, not SQLite)
- Celery in EAGER mode (tasks run synchronously, in-process)
- All external APIs mocked
- Fast password hasher
- No S3 (local file storage)
"""
from .base import *

SECRET_KEY = 'test-secret-key-not-for-production'
DEBUG = False
ALLOWED_HOSTS = ['*']

# Real PostgreSQL — same engine as production
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': 'markethub_test',
        'USER': 'markethub_user',
        'PASSWORD': 'strongpassword',
        'HOST': 'localhost',
        'PORT': '5432',
        'TEST': {
            'NAME': 'markethub_test',
        },
        'CONN_MAX_AGE': 0,
    }
}

# Celery — ALWAYS_EAGER so tasks run synchronously in tests
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BROKER_URL = 'memory://'
CELERY_RESULT_BACKEND = 'cache+memory://'

# Fast password hashing in tests
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

# Disable S3 — use local filesystem
DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
MEDIA_ROOT = '/tmp/markethub_test_media/'

# Fake external API keys
STRIPE_SECRET_KEY = 'sk_test_fake'
STRIPE_WEBHOOK_SECRET = 'whsec_test_fake'
PAYPAL_CLIENT_ID = 'paypal_test_fake'
PAYPAL_CLIENT_SECRET = 'paypal_secret_fake'
SENDGRID_API_KEY = 'sg_test_fake'
AWS_ACCESS_KEY_ID = 'fake_key'
AWS_SECRET_ACCESS_KEY = 'fake_secret'

# Disable request signing middleware in tests
MIDDLEWARE = [m for m in MIDDLEWARE if 'RequestSigning' not in m]

# Silence logging in tests
LOGGING = {
    'version': 1,
    'disable_existing_loggers': True,
    'handlers': {'null': {'class': 'logging.NullHandler'}},
    'root': {'handlers': ['null']},
}

# Use in-memory dummy cache in tests — no Redis required
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
    }
}
