"""
Production-grade Unit Tests — logistics app
Models: Shipment, CourierWebhookLog
Covers: fields, defaults, choices, constraints, cascades,
        OneToOne behavior, str, all statuses, all couriers
"""
import uuid
from decimal import Decimal
from django.test import TestCase
from django.db import IntegrityError
from django.utils import timezone
import datetime


# ─────────────────────────── Helpers ───────────────────────────

def make_user(role='buyer'):
    from apps.users.models import CustomUser
    uid = uuid.uuid4().hex[:8]
    return CustomUser.objects.create_user(
        email=f'{role}_{uid}@test.com',
        password='StrongPass123!',
        role=role,
        is_active=True,
    )


def make_order(buyer=None):
    from apps.orders.models import Order
    if buyer is None:
        buyer = make_user(role='buyer')
    return Order.objects.create(
        buyer=buyer,
        status='processing',
        subtotal=Decimal('200.00'),
        total_amount=Decimal('200.00'),
        shipping_address={'city': 'Karachi'},
    )


def make_shipment(order=None, courier='tcs', tracking='TCS-001', **kwargs):
    from apps.logistics.models import Shipment
    if order is None:
        order = make_order()
    return Shipment.objects.create(
        order=order,
        courier=courier,
        tracking_number=tracking,
        **kwargs,
    )


# ═══════════════════════════ Shipment Fields ═══════════════════════════

class TestShipmentFields(TestCase):

    def test_pk_is_uuid(self):
        s = make_shipment()
        self.assertIsInstance(s.id, uuid.UUID)

    def test_status_default_created(self):
        from apps.logistics.models import Shipment
        s = make_shipment()
        self.assertEqual(s.status, Shipment.STATUS_CREATED)
        self.assertEqual(s.status, 'Created')

    def test_tracking_number_blank_default(self):
        from apps.logistics.models import Shipment
        order = make_order()
        s = Shipment.objects.create(order=order, courier='tcs')
        self.assertEqual(s.tracking_number, '')

    def test_waybill_url_blank_default(self):
        s = make_shipment()
        self.assertEqual(s.waybill_url, '')

    def test_label_url_blank_default(self):
        s = make_shipment()
        self.assertEqual(s.label_url, '')

    def test_estimated_delivery_nullable(self):
        s = make_shipment()
        self.assertIsNone(s.estimated_delivery)

    def test_actual_delivery_nullable(self):
        s = make_shipment()
        self.assertIsNone(s.actual_delivery)

    def test_created_at_set(self):
        before = timezone.now()
        s = make_shipment()
        self.assertGreaterEqual(s.created_at, before)

    def test_updated_at_changes_on_save(self):
        import time
        s = make_shipment()
        first = s.updated_at
        time.sleep(0.05)
        s.status = 'PickedUp'
        s.save()
        s.refresh_from_db()
        self.assertGreater(s.updated_at, first)

    def test_estimated_delivery_stored(self):
        tomorrow = datetime.date.today() + datetime.timedelta(days=1)
        s = make_shipment(estimated_delivery=tomorrow)
        s.refresh_from_db()
        self.assertEqual(s.estimated_delivery, tomorrow)

    def test_actual_delivery_stored(self):
        now = timezone.now()
        s = make_shipment(actual_delivery=now)
        s.refresh_from_db()
        self.assertIsNotNone(s.actual_delivery)

    def test_waybill_url_stored(self):
        url = 'https://courier.com/waybill/123.pdf'
        s = make_shipment(waybill_url=url)
        s.refresh_from_db()
        self.assertEqual(s.waybill_url, url)

    def test_label_url_stored(self):
        url = 'https://courier.com/label/123.pdf'
        s = make_shipment(label_url=url)
        s.refresh_from_db()
        self.assertEqual(s.label_url, url)


# ═══════════════════════════ Shipment Couriers ═══════════════════════════

class TestShipmentCouriers(TestCase):

    def test_courier_tcs(self):
        from apps.logistics.models import Shipment
        s = make_shipment(courier=Shipment.COURIER_TCS)
        self.assertEqual(s.courier, 'tcs')

    def test_courier_leopards(self):
        from apps.logistics.models import Shipment
        s = make_shipment(courier=Shipment.COURIER_LEOPARDS)
        self.assertEqual(s.courier, 'leopards')

    def test_courier_fedex(self):
        from apps.logistics.models import Shipment
        s = make_shipment(courier=Shipment.COURIER_FEDEX)
        self.assertEqual(s.courier, 'fedex')

    def test_courier_choices_count(self):
        from apps.logistics.models import Shipment
        self.assertEqual(len(Shipment.COURIER_CHOICES), 3)


# ═══════════════════════════ Shipment Statuses ═══════════════════════════

class TestShipmentStatuses(TestCase):

    def _update_status(self, status):
        from apps.logistics.models import Shipment
        s = make_shipment()
        s.status = status
        s.save()
        s.refresh_from_db()
        self.assertEqual(s.status, status)

    def test_status_created(self):
        self._update_status('Created')

    def test_status_picked_up(self):
        self._update_status('PickedUp')

    def test_status_in_transit(self):
        self._update_status('InTransit')

    def test_status_out_for_delivery(self):
        self._update_status('OutForDelivery')

    def test_status_delivered(self):
        self._update_status('Delivered')

    def test_status_failed(self):
        self._update_status('Failed')

    def test_status_returned(self):
        self._update_status('Returned')

    def test_status_choices_count(self):
        from apps.logistics.models import Shipment
        self.assertEqual(len(Shipment.STATUS_CHOICES), 7)

    def test_status_constants_match_values(self):
        from apps.logistics.models import Shipment
        self.assertEqual(Shipment.STATUS_CREATED, 'Created')
        self.assertEqual(Shipment.STATUS_PICKED_UP, 'PickedUp')
        self.assertEqual(Shipment.STATUS_IN_TRANSIT, 'InTransit')
        self.assertEqual(Shipment.STATUS_OUT_FOR_DELIVERY, 'OutForDelivery')
        self.assertEqual(Shipment.STATUS_DELIVERED, 'Delivered')
        self.assertEqual(Shipment.STATUS_FAILED, 'Failed')
        self.assertEqual(Shipment.STATUS_RETURNED, 'Returned')


# ═══════════════════════════ Shipment OneToOne Constraint ═══════════════════════════

class TestShipmentOneToOne(TestCase):

    def test_one_shipment_per_order(self):
        """OneToOneField — second shipment for same order must raise."""
        from apps.logistics.models import Shipment
        order = make_order()
        Shipment.objects.create(order=order, courier='tcs', tracking_number='T1')
        with self.assertRaises(IntegrityError):
            Shipment.objects.create(order=order, courier='fedex', tracking_number='T2')

    def test_different_orders_can_have_shipments(self):
        from apps.logistics.models import Shipment
        o1 = make_order()
        o2 = make_order()
        Shipment.objects.create(order=o1, courier='tcs', tracking_number='T1')
        Shipment.objects.create(order=o2, courier='leopards', tracking_number='T2')
        self.assertEqual(Shipment.objects.count(), 2)


# ═══════════════════════════ Shipment Cascades ═══════════════════════════

class TestShipmentCascades(TestCase):

    def test_deleting_order_blocked_by_protect(self):
        """order is OneToOneField(PROTECT) — cannot delete order with shipment."""
        from django.db.models import ProtectedError
        order = make_order()
        make_shipment(order=order)
        with self.assertRaises(ProtectedError):
            order.delete()


# ═══════════════════════════ Shipment Str ═══════════════════════════

class TestShipmentStr(TestCase):

    def test_str_contains_courier_tracking_status(self):
        s = make_shipment(courier='tcs', tracking='TCS-999')
        result = str(s)
        self.assertIn('tcs', result)
        self.assertIn('TCS-999', result)
        self.assertIn('Created', result)


# ═══════════════════════════ CourierWebhookLog Fields ═══════════════════════════

class TestCourierWebhookLogFields(TestCase):

    def _make_log(self, **kwargs):
        from apps.logistics.models import CourierWebhookLog
        defaults = dict(
            courier='tcs',
            tracking_number='TCS-001',
            raw_payload={'status': 'InTransit'},
        )
        defaults.update(kwargs)
        return CourierWebhookLog.objects.create(**defaults)

    def test_processed_default_false(self):
        log = self._make_log()
        self.assertFalse(log.processed)

    def test_error_message_blank_default(self):
        log = self._make_log()
        self.assertEqual(log.error_message, '')

    def test_raw_payload_default_empty_dict(self):
        from apps.logistics.models import CourierWebhookLog
        log = CourierWebhookLog.objects.create(
            courier='tcs', tracking_number='T-EMPTY',
        )
        self.assertEqual(log.raw_payload, {})

    def test_received_at_set_on_create(self):
        before = timezone.now()
        log = self._make_log()
        self.assertGreaterEqual(log.received_at, before)

    def test_raw_payload_stores_data(self):
        payload = {'status': 'Delivered', 'timestamp': '2024-01-01T12:00:00Z'}
        log = self._make_log(raw_payload=payload)
        log.refresh_from_db()
        self.assertEqual(log.raw_payload['status'], 'Delivered')

    def test_mark_processed(self):
        log = self._make_log()
        log.processed = True
        log.save()
        log.refresh_from_db()
        self.assertTrue(log.processed)

    def test_error_message_stored(self):
        log = self._make_log(error_message='Courier API timeout')
        log.refresh_from_db()
        self.assertEqual(log.error_message, 'Courier API timeout')

    def test_no_fk_to_shipment_intentional(self):
        """WebhookLog uses tracking_number string — no FK to Shipment.
        Webhook may arrive before shipment is created."""
        from apps.logistics.models import CourierWebhookLog
        self.assertFalse(hasattr(CourierWebhookLog, 'shipment'))

    def test_multiple_logs_same_tracking_number(self):
        """Same tracking number can have multiple webhook logs."""
        from apps.logistics.models import CourierWebhookLog
        self._make_log(tracking_number='TCS-MULTI', raw_payload={'status': 'PickedUp'})
        self._make_log(tracking_number='TCS-MULTI', raw_payload={'status': 'InTransit'})
        count = CourierWebhookLog.objects.filter(tracking_number='TCS-MULTI').count()
        self.assertEqual(count, 2)

    def test_different_couriers_same_tracking(self):
        """No unique constraint on tracking_number — different couriers can share it."""
        self._make_log(courier='tcs', tracking_number='SHARED-001')
        self._make_log(courier='leopards', tracking_number='SHARED-001')
        from apps.logistics.models import CourierWebhookLog
        self.assertEqual(
            CourierWebhookLog.objects.filter(tracking_number='SHARED-001').count(), 2
        )

