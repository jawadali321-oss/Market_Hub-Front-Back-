# MarketHub — Full-Stack Marketplace Platform

> **Version 2.0** | Django 4.2 + PostgreSQL 15 + Redis 7 + Celery  
> SRS v2.0 · All critical bugs fixed · Production-ready

---

## Prerequisites

| Tool | Version |
|------|---------|
| Docker | 24+ |
| Docker Compose | v2+ |
| Python | 3.12 (inside container) |

---

## Quick Start

```bash
# 1. Clone and enter project
git clone <repo-url>
cd markethub_project

# 2. Configure environment
cp .env.example .env
# Edit .env with your actual keys (see table below)

# 3. Start all services
docker-compose up -d

# 4. Run migrations
docker-compose exec web python manage.py migrate

# 5. Create superuser (use any email/password)
docker-compose exec web python manage.py createsuperuser

# 6. Collect static files
docker-compose exec web python manage.py collectstatic --noinput
```

---

## Service URLs

| Service | URL |
|---------|-----|
| API | http://localhost:8000/api/v1/ |
| Swagger UI | http://localhost:8000/api/docs/ |
| Django Admin | http://localhost:8000/mh-internal-admin-x7k2/ |
| Health Check | http://localhost:8000/api/health/ |
| Readiness | http://localhost:8000/api/ready/ |
| Prometheus Metrics | http://localhost:8000/metrics |
| Grafana | http://localhost:3000 |
| Prometheus | http://localhost:9090 |

> ⚠️ Admin URL is `/mh-internal-admin-x7k2/` (not `/admin/`) for security.

---

## Required `.env` Variables

| Variable | Example | Notes |
|----------|---------|-------|
| `SECRET_KEY` | `django-insecure-CHANGE-IN-PROD-50chars+` | Min 50 chars in prod |
| `DEBUG` | `True` | Set `False` in production |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Space-free comma list |
| `DB_NAME` | `markethub_db` | |
| `DB_USER` | `markethub_user` | |
| `DB_PASS` | `strongpassword` | |
| `DB_HOST` | `db` | Docker service name |
| `DB_PORT` | `5432` | |
| `REDIS_URL` | `redis://redis:6379/0` | |
| `AWS_ACCESS_KEY_ID` | `AKIA...` | |
| `AWS_SECRET_ACCESS_KEY` | `...` | |
| `AWS_S3_REGION_NAME` | `us-east-1` | |
| `AWS_STORAGE_BUCKET_NAME` | `markethub-media` | Public media bucket |
| `AWS_S3_KYC_BUCKET_NAME` | `markethub-kyc` | Private KYC bucket |
| `STRIPE_SECRET_KEY` | `sk_test_...` | |
| `STRIPE_WEBHOOK_SECRET` | `whsec_...` | From `stripe listen` output |
| `PAYPAL_CLIENT_ID` | `...` | |
| `PAYPAL_CLIENT_SECRET` | `...` | |
| `PAYPAL_MODE` | `sandbox` | `sandbox` or `live` |
| `FIREBASE_SERVICE_ACCOUNT_JSON` | `{...}` | Full JSON from Firebase console |
| `SENDGRID_API_KEY` | `SG.xxx` | |
| `SENDGRID_FROM_EMAIL` | `noreply@markethub.com` | |
| `TCS_API_KEY` | `sandbox-key` | |
| `LEOPARDS_API_KEY` | `sandbox-key` | |
| `LOW_STOCK_THRESHOLD` | `10` | |
| `ESCROW_RELEASE_DAYS` | `3` | |
| `SENTRY_DSN` | `https://xxx@o0.ingest.sentry.io/xxx` | |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `http://tempo:4317` | |

---

## Docker Commands

```bash
# Start all services
docker-compose up -d

# View Django logs
docker-compose logs -f web

# View Celery logs
docker-compose logs -f celery_worker

# Run migrations
docker-compose exec web python manage.py makemigrations
docker-compose exec web python manage.py migrate

# Run tests with coverage
docker-compose exec web pytest --cov=apps --cov-report=term-missing

# Stripe local webhook (development)
stripe listen --forward-to localhost:8000/api/v1/payments/webhook/stripe/

# Stop all services
docker-compose down

# Stop and remove volumes (full reset)
docker-compose down -v
```

---

## Testing

```bash
# Full test suite with coverage
pytest --cov=apps --cov-report=term-missing

# Specific app
pytest apps/users/ -v

# Specific test file
pytest apps/orders/tests.py -v

# With HTML coverage report
pytest --cov=apps --cov-report=html
# Open htmlcov/index.html in browser
```

Coverage target: **≥ 80%** per NFR-MAINT-001.

---

## Apple Pay / Google Pay Setup

Apple Pay and Google Pay are supported via Stripe automatically:

1. **Backend**: Uses `PaymentIntent` with `payment_method_types=['card']` — Stripe handles Apple/Google Pay routing transparently.
2. **Apple Pay domain verification** (required for web):
   ```python
   from apps.payments.apple_google_pay import register_apple_pay_domain
   register_apple_pay_domain('yourdomain.com')
   ```
3. **Android app**: Use `Stripe Android SDK PaymentSheet` — it auto-detects Google Pay.

---

## Observability

| Tool | URL | Purpose |
|------|-----|---------|
| Sentry | Configured via `SENTRY_DSN` | Error tracking |
| Grafana | http://localhost:3000 | Dashboards |
| Prometheus | http://localhost:9090 | Metrics |
| OpenTelemetry | `OTEL_EXPORTER_OTLP_ENDPOINT` | Distributed tracing |

---

## Common Errors & Fixes

| Error | Cause | Fix |
|-------|-------|-----|
| `ModuleNotFoundError: qrcode` | Missing package | `pip install qrcode[pil]==7.4.2` |
| `relation 'X' does not exist` | Migration not applied | `manage.py migrate` |
| `JWT: token not valid` | Wrong SECRET_KEY | Check `.env SECRET_KEY`; re-login |
| `Circuit OPEN error` | Courier API down | Normal — resets in 60s |
| `S3 upload fails` | Wrong AWS credentials | Check `AWS_ACCESS_KEY_ID` + secret |
| `Stripe webhook 400` | Wrong webhook secret | Use `stripe listen` output for `STRIPE_WEBHOOK_SECRET` |
| `stock goes negative` | Race condition | `select_for_update()` is already in `CheckoutView` |
| `Celery task not running` | Redis disconnected | `docker-compose up -d redis` |

---

## Production Deployment

```bash
# Build production image
docker build -t markethub:latest .

# Run with production settings
DJANGO_SETTINGS_MODULE=config.settings.prod docker-compose -f docker-compose.prod.yml up -d
```

Production checklist:
- [ ] `DEBUG=False`
- [ ] `SECRET_KEY` is 50+ random characters
- [ ] `ALLOWED_HOSTS` set to your domain
- [ ] PostgreSQL on separate managed service (Multi-AZ)
- [ ] Redis on managed service (ElastiCache / Upstash)
- [ ] S3 buckets created (media + kyc, correct ACLs)
- [ ] Stripe webhook endpoint registered
- [ ] Apple Pay domain verified (if using web frontend)
- [ ] Sentry DSN configured
- [ ] `stripe listen` replaced with proper webhook endpoint URL

---

*MarketHub v2.0 — Shahid Raheem (BCSF23M555) · Jawad Ali (BCSF23M541) · Murtaza Ali (BCSF23M553)*  
*BCS Spring 2023 | Upwork Contract-to-hire | $15,000 Fixed-price*
