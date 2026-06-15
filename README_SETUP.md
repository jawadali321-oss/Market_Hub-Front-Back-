# MarketHub Backend Setup Guide

## Session 1 - Foundation + Auth

### Prerequisites
- Docker & Docker Compose installed
- Python 3.12+ (for local dev)

### Setup Steps

1. Run all setup scripts in order (from this directory):
```bash
bash setup_s1_part1.sh   # Core files: requirements, docker, .env
bash setup_s1_part2.sh   # Django settings
bash setup_s1_part3.sh   # Config: urls, wsgi, middleware, health, celery
bash setup_s1_part4.sh   # Users app: models, managers, permissions
bash setup_s1_part5.sh   # Users app: serializers, views, urls, tasks, signals
bash setup_s1_part6.sh   # Migrations placeholder, stub apps, tests
```

2. Copy `.env.example` to `.env` and fill in your values:
```bash
cp .env.example .env
# Edit .env with your credentials
```

3. Start Docker services:
```bash
docker-compose up -d
```

4. Run migrations:
```bash
docker-compose exec web python manage.py makemigrations
docker-compose exec web python manage.py migrate
```

5. Create superuser:
```bash
docker-compose exec web python manage.py createsuperuser
```

6. Test the API:
- Swagger: http://localhost:8000/api/docs/
- Health: http://localhost:8000/api/health/
- Metrics: http://localhost:8000/metrics

### Run Tests
```bash
docker-compose exec web pytest --cov=apps
```

### After Session 1 is verified:
Zip the project:
```bash
cd .. && zip -r markethub_s1.zip markethub_project/
```
