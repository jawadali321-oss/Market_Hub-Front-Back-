#!/usr/bin/env bash
# =============================================================================
# MarketHub — Test Runner
# =============================================================================
set -e

echo ""
echo "============================================"
echo " MarketHub Production Simulation Tests"
echo "============================================"

# Check if PostgreSQL is accessible
echo "[1/4] Checking PostgreSQL connection..."
python -c "
import django, os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.test')
django.setup()
from django.db import connection
connection.ensure_connection()
print('  PostgreSQL: OK')
"

# Run migrations
echo "[2/4] Running migrations..."
python manage.py migrate --settings=config.settings.test --verbosity=0
echo "  Migrations: OK"

echo "[3/4] Running tests..."
echo ""

# Layer 1: Unit tests (fast)
echo "--- LAYER 1: Unit Tests ---"
pytest apps/tests/test_unit_payments.py -v --tb=short -m unit 2>&1 | tail -20

# Layer 2: Integration tests
echo ""
echo "--- LAYER 2: Integration Tests ---"
pytest apps/tests/test_integration_payments.py apps/tests/test_idempotency.py \
    -v --tb=short 2>&1 | tail -40

# Layer 3: E2E tests
echo ""
echo "--- LAYER 3: End-to-End Flow Tests ---"
pytest apps/tests/test_e2e_flows.py -v --tb=short 2>&1 | tail -20

# Layer 4: Failure simulation
echo ""
echo "--- LAYER 4: Failure Simulation ---"
pytest apps/tests/test_failure_simulation.py -v --tb=short 2>&1 | tail -20

# Layer 5: Concurrency (uses TransactionTestCase — slower)
echo ""
echo "--- LAYER 5: Concurrency & Race Conditions ---"
pytest apps/tests/test_concurrency.py -v --tb=short 2>&1 | tail -20

echo ""
echo "[4/4] Full suite summary:"
pytest apps/tests/ --tb=line -q 2>&1 | tail -15

echo ""
echo "============================================"
echo " Done."
echo "============================================"
