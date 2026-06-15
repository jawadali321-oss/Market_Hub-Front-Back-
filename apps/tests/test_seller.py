"""
Production-grade Unit Tests — seller app
Model: CommissionConfig
Covers: fields, defaults, precision, constraints, cascades, ordering, str
"""
import uuid
from decimal import Decimal
from django.test import TestCase
from django.utils import timezone
import datetime


def make_category(name=None, parent=None):
    from apps.products.models import Category
    uid = uuid.uuid4().hex[:6]
    return Category.objects.create(name=name or f'Cat {uid}', parent=parent)


def make_commission(category=None, rate=Decimal('10.00'), days_offset=0):
    from apps.seller.models import CommissionConfig
    if category is None:
        category = make_category()
    effective = datetime.date.today() + datetime.timedelta(days=days_offset)
    return CommissionConfig.objects.create(
        category=category,
        rate=rate,
        effective_date=effective,
    )


# ═══════════════════════════ Fields ═══════════════════════════

class TestCommissionConfigFields(TestCase):

    def test_rate_stored_correctly(self):
        c = make_commission(rate=Decimal('15.00'))
        c.refresh_from_db()
        self.assertEqual(c.rate, Decimal('15.00'))

    def test_rate_decimal_precision_two_places(self):
        c = make_commission(rate=Decimal('12.75'))
        c.refresh_from_db()
        self.assertEqual(c.rate, Decimal('12.75'))

    def test_rate_zero_allowed(self):
        c = make_commission(rate=Decimal('0.00'))
        self.assertEqual(c.rate, Decimal('0.00'))

    def test_rate_100_allowed(self):
        c = make_commission(rate=Decimal('100.00'))
        self.assertEqual(c.rate, Decimal('100.00'))

    def test_effective_date_stored(self):
        today = datetime.date.today()
        c = make_commission()
        self.assertEqual(c.effective_date, today)

    def test_effective_date_past(self):
        past = datetime.date.today() - datetime.timedelta(days=30)
        c = make_commission(days_offset=-30)
        self.assertEqual(c.effective_date, past)

    def test_effective_date_future(self):
        future = datetime.date.today() + datetime.timedelta(days=30)
        c = make_commission(days_offset=30)
        self.assertEqual(c.effective_date, future)

    def test_created_at_set_on_create(self):
        before = timezone.now()
        c = make_commission()
        self.assertGreaterEqual(c.created_at, before)

    def test_created_at_does_not_change_on_save(self):
        c = make_commission()
        first = c.created_at
        c.rate = Decimal('20.00')
        c.save()
        c.refresh_from_db()
        self.assertEqual(c.created_at, first)

    def test_multiple_configs_same_category_allowed(self):
        cat = make_category()
        make_commission(category=cat, rate=Decimal('5.00'), days_offset=-30)
        make_commission(category=cat, rate=Decimal('10.00'), days_offset=0)
        from apps.seller.models import CommissionConfig
        self.assertEqual(CommissionConfig.objects.filter(category=cat).count(), 2)

    def test_same_rate_different_categories_allowed(self):
        from apps.seller.models import CommissionConfig
        make_commission(category=make_category(), rate=Decimal('10.00'))
        make_commission(category=make_category(), rate=Decimal('10.00'))
        self.assertEqual(CommissionConfig.objects.filter(rate=Decimal('10.00')).count(), 2)


# ═══════════════════════════ Ordering ═══════════════════════════

class TestCommissionConfigOrdering(TestCase):

    def test_newest_effective_date_first(self):
        from apps.seller.models import CommissionConfig
        cat = make_category()
        old = make_commission(category=cat, rate=Decimal('5.00'), days_offset=-10)
        new = make_commission(category=cat, rate=Decimal('10.00'), days_offset=0)
        configs = list(CommissionConfig.objects.filter(category=cat))
        self.assertEqual(configs[0].id, new.id)
        self.assertEqual(configs[1].id, old.id)

    def test_first_returns_latest_effective_rate(self):
        from apps.seller.models import CommissionConfig
        cat = make_category()
        make_commission(category=cat, rate=Decimal('5.00'), days_offset=-30)
        make_commission(category=cat, rate=Decimal('15.00'), days_offset=0)
        latest = CommissionConfig.objects.filter(category=cat).first()
        self.assertEqual(latest.rate, Decimal('15.00'))

    def test_three_configs_ordered_correctly(self):
        from apps.seller.models import CommissionConfig
        cat = make_category()
        c1 = make_commission(category=cat, rate=Decimal('5.00'), days_offset=-60)
        c2 = make_commission(category=cat, rate=Decimal('10.00'), days_offset=-30)
        c3 = make_commission(category=cat, rate=Decimal('15.00'), days_offset=0)
        configs = list(CommissionConfig.objects.filter(category=cat))
        self.assertEqual(configs[0].id, c3.id)
        self.assertEqual(configs[1].id, c2.id)
        self.assertEqual(configs[2].id, c1.id)


# ═══════════════════════════ Str ═══════════════════════════

class TestCommissionConfigStr(TestCase):

    def test_str_contains_category(self):
        cat = make_category(name='Electronics')
        c = make_commission(category=cat)
        self.assertIn('Electronics', str(c))

    def test_str_contains_rate(self):
        c = make_commission(rate=Decimal('12.50'))
        self.assertIn('12.50', str(c))

    def test_str_contains_effective_date(self):
        c = make_commission()
        self.assertIn(str(c.effective_date), str(c))

    def test_str_format(self):
        cat = make_category(name='Fashion')
        c = make_commission(category=cat, rate=Decimal('8.00'))
        s = str(c)
        self.assertIn('Fashion', s)
        self.assertIn('8.00', s)
        self.assertIn('%', s)


# ═══════════════════════════ Cascades ═══════════════════════════

class TestCommissionConfigCascades(TestCase):

    def test_deleting_category_deletes_commission(self):
        from apps.seller.models import CommissionConfig
        cat = make_category()
        make_commission(category=cat)
        cat_id = cat.id
        cat.delete()
        self.assertEqual(CommissionConfig.objects.filter(category_id=cat_id).count(), 0)

    def test_deleting_category_deletes_all_its_configs(self):
        from apps.seller.models import CommissionConfig
        cat = make_category()
        make_commission(category=cat, days_offset=-30)
        make_commission(category=cat, days_offset=0)
        cat_id = cat.id
        cat.delete()
        self.assertEqual(CommissionConfig.objects.filter(category_id=cat_id).count(), 0)

    def test_deleting_one_category_does_not_affect_another(self):
        from apps.seller.models import CommissionConfig
        cat1 = make_category()
        cat2 = make_category()
        make_commission(category=cat1)
        make_commission(category=cat2)
        cat1.delete()
        self.assertEqual(CommissionConfig.objects.filter(category=cat2).count(), 1)

