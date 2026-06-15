"""Development settings."""
from .base import *  # noqa
import os  # noqa

DEBUG = True

INSTALLED_APPS += ['django_extensions']

# Use local file storage in dev if S3 not configured
if not AWS_ACCESS_KEY_ID:
    DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'

# Email backend for dev (print to console)
EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend')

# Disable HMAC signing check in dev
REQUEST_SIGNING_ENABLED = False

# Allow all hosts in dev
ALLOWED_HOSTS = ['*']

import os as _os
# Use SQLite when DB_HOST is not reachable (local dev without Docker)
if _os.environ.get('USE_SQLITE', '1') == '1':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'test_db.sqlite3',
        }
    }
