"""
Part 1 Coverage Tests:
- config/health_views.py
- config/middleware.py
- config/exceptions.py
- apps/users/managers.py
- apps/users/permissions.py
- apps/notifications/serializers.py
"""
import hashlib
import hmac
import time
import uuid
from unittest.mock import patch, MagicMock

from django.test import TestCase, RequestFactory
from django.http import JsonResponse
from rest_framework.test import APIClient
from rest_framework.response import Response
from rest_framework import status
from rest_framework.exceptions import ValidationError, NotFound


def make_user(role='buyer', is_verified=True, is_active=True, **kwargs):
    from apps.users.models import CustomUser
    email = kwargs.pop('email', f'{role}_{uuid.uuid4().hex[:8]}@test.com')
    user = CustomUser.objects.create_user(
        email=email, password='StrongPass123!', role=role, **kwargs,
    )
    user.is_verified = is_verified
    user.is_active = is_active
    user.save(update_fields=['is_verified', 'is_active'])
    return user


# ──────────────────────────────────────────────
# config/health_views.py
# ──────────────────────────────────────────────

class TestHealthCheckView(TestCase):

    def setUp(self):
        self.factory = RequestFactory()

    def _make_request(self):
        return self.factory.get('/api/health/')

    def test_health_check_all_ok_no_s3(self):
        from config.health_views import health_check
        request = self._make_request()
        with patch('config.health_views.settings') as ms, \
             patch('config.health_views.cache') as mc, \
             patch('config.health_views.connection') as mconn:
            ms.AWS_ACCESS_KEY_ID = ''
            mc.get.return_value = 'ok'
            cm = MagicMock()
            mconn.cursor.return_value.__enter__ = MagicMock(return_value=cm)
            mconn.cursor.return_value.__exit__ = MagicMock(return_value=False)
            response = health_check(request)
        import json
        data = json.loads(response.content)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['db'], 'ok')
        self.assertEqual(data['redis'], 'ok')
        self.assertEqual(data['s3'], 'not_configured')

    def test_health_check_db_error(self):
        from config.health_views import health_check
        request = self._make_request()
        with patch('config.health_views.settings') as ms, \
             patch('config.health_views.cache') as mc, \
             patch('config.health_views.connection') as mconn:
            ms.AWS_ACCESS_KEY_ID = ''
            mc.get.return_value = 'ok'
            mconn.cursor.side_effect = Exception('DB down')
            response = health_check(request)
        import json
        data = json.loads(response.content)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(data['db'], 'error')

    def test_health_check_redis_error(self):
        from config.health_views import health_check
        request = self._make_request()
        with patch('config.health_views.settings') as ms, \
             patch('config.health_views.cache') as mc, \
             patch('config.health_views.connection') as mconn:
            ms.AWS_ACCESS_KEY_ID = ''
            mc.set.side_effect = Exception('Redis down')
            cm = MagicMock()
            mconn.cursor.return_value.__enter__ = MagicMock(return_value=cm)
            mconn.cursor.return_value.__exit__ = MagicMock(return_value=False)
            response = health_check(request)
        import json
        data = json.loads(response.content)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(data['redis'], 'error')

    def test_health_check_redis_bad_value(self):
        from config.health_views import health_check
        request = self._make_request()
        with patch('config.health_views.settings') as ms, \
             patch('config.health_views.cache') as mc, \
             patch('config.health_views.connection') as mconn:
            ms.AWS_ACCESS_KEY_ID = ''
            mc.get.return_value = 'wrong'
            cm = MagicMock()
            mconn.cursor.return_value.__enter__ = MagicMock(return_value=cm)
            mconn.cursor.return_value.__exit__ = MagicMock(return_value=False)
            response = health_check(request)
        import json
        data = json.loads(response.content)
        self.assertEqual(data['redis'], 'error')

    def test_health_check_s3_ok(self):
        from config.health_views import health_check
        request = self._make_request()
        with patch('config.health_views.settings') as ms, \
             patch('config.health_views.cache') as mc, \
             patch('config.health_views.connection') as mconn, \
             patch('config.health_views.boto3') as mboto:
            ms.AWS_ACCESS_KEY_ID = 'AKIAIOSFODNN7EXAMPLE'
            ms.AWS_SECRET_ACCESS_KEY = 'secret'
            ms.AWS_S3_REGION_NAME = 'us-east-1'
            ms.AWS_STORAGE_BUCKET_NAME = 'test-bucket'
            mc.get.return_value = 'ok'
            cm = MagicMock()
            mconn.cursor.return_value.__enter__ = MagicMock(return_value=cm)
            mconn.cursor.return_value.__exit__ = MagicMock(return_value=False)
            mock_s3 = MagicMock()
            mboto.client.return_value = mock_s3
            response = health_check(request)
        import json
        data = json.loads(response.content)
        self.assertEqual(data['s3'], 'ok')

    def test_health_check_s3_error(self):
        from config.health_views import health_check
        request = self._make_request()
        with patch('config.health_views.settings') as ms, \
             patch('config.health_views.cache') as mc, \
             patch('config.health_views.connection') as mconn, \
             patch('config.health_views.boto3') as mboto:
            ms.AWS_ACCESS_KEY_ID = 'AKIAIOSFODNN7EXAMPLE'
            ms.AWS_SECRET_ACCESS_KEY = 'secret'
            ms.AWS_S3_REGION_NAME = 'us-east-1'
            ms.AWS_STORAGE_BUCKET_NAME = 'test-bucket'
            mc.get.return_value = 'ok'
            cm = MagicMock()
            mconn.cursor.return_value.__enter__ = MagicMock(return_value=cm)
            mconn.cursor.return_value.__exit__ = MagicMock(return_value=False)
            mock_s3 = MagicMock()
            mock_s3.head_bucket.side_effect = Exception('S3 down')
            mboto.client.return_value = mock_s3
            response = health_check(request)
        import json
        data = json.loads(response.content)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(data['s3'], 'error')

    def test_readiness_check_ok(self):
        from config.health_views import readiness_check
        request = self.factory.get('/api/ready/')
        with patch('config.health_views.connection') as mconn:
            cm = MagicMock()
            mconn.cursor.return_value.__enter__ = MagicMock(return_value=cm)
            mconn.cursor.return_value.__exit__ = MagicMock(return_value=False)
            response = readiness_check(request)
        import json
        data = json.loads(response.content)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(data['status'], 'ready')

    def test_readiness_check_db_down(self):
        from config.health_views import readiness_check
        request = self.factory.get('/api/ready/')
        with patch('config.health_views.connection') as mconn:
            mconn.cursor.side_effect = Exception('DB down')
            response = readiness_check(request)
        import json
        data = json.loads(response.content)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(data['status'], 'not_ready')

    def test_metrics_view(self):
        from config.health_views import metrics_view
        request = self.factory.get('/metrics')
        response = metrics_view(request)
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/plain', response['Content-Type'])


# ──────────────────────────────────────────────
# config/middleware.py
# ──────────────────────────────────────────────

class TestRequestLoggingMiddleware(TestCase):

    def setUp(self):
        self.factory = RequestFactory()

    def _make_middleware(self, get_response=None):
        from config.middleware import RequestLoggingMiddleware
        if get_response is None:
            get_response = MagicMock(return_value=MagicMock(status_code=200))
        return RequestLoggingMiddleware(get_response)

    def test_logs_normal_request(self):
        mw = self._make_middleware()
        request = self.factory.get('/api/v1/products/')
        request.user = MagicMock(is_authenticated=True, id=1)
        with patch('config.middleware.logger') as ml:
            mw(request)
            ml.info.assert_called_once()

    def test_skips_health_check_logging(self):
        mw = self._make_middleware()
        request = self.factory.get('/api/health/')
        request.user = MagicMock(is_authenticated=False)
        with patch('config.middleware.logger') as ml:
            mw(request)
            ml.info.assert_not_called()

    def test_skips_metrics_logging(self):
        mw = self._make_middleware()
        request = self.factory.get('/metrics')
        request.user = MagicMock(is_authenticated=False)
        with patch('config.middleware.logger') as ml:
            mw(request)
            ml.info.assert_not_called()

    def test_get_client_ip_from_x_forwarded_for(self):
        from config.middleware import RequestLoggingMiddleware
        mw = RequestLoggingMiddleware(MagicMock())
        request = self.factory.get('/')
        request.META['HTTP_X_FORWARDED_FOR'] = '1.2.3.4, 5.6.7.8'
        ip = mw._get_client_ip(request)
        self.assertEqual(ip, '1.2.3.4')

    def test_get_client_ip_from_remote_addr(self):
        from config.middleware import RequestLoggingMiddleware
        mw = RequestLoggingMiddleware(MagicMock())
        request = self.factory.get('/')
        request.META.pop('HTTP_X_FORWARDED_FOR', None)
        request.META['REMOTE_ADDR'] = '9.9.9.9'
        ip = mw._get_client_ip(request)
        self.assertEqual(ip, '9.9.9.9')

    def test_unauthenticated_user_logs_none(self):
        mw = self._make_middleware()
        request = self.factory.get('/api/v1/products/')
        request.user = MagicMock(is_authenticated=False)
        with patch('config.middleware.logger') as ml:
            mw(request)
            call_kwargs = ml.info.call_args[1]['extra']
            self.assertIsNone(call_kwargs['user_id'])


class TestRequestSigningMiddleware(TestCase):

    def setUp(self):
        self.factory = RequestFactory()
        self.secret = 'test-signing-secret'

    def _make_middleware(self, enabled=True):
        from config.middleware import RequestSigningMiddleware
        get_response = MagicMock(return_value=MagicMock(status_code=200))
        with patch('config.middleware.settings') as ms:
            ms.REQUEST_SIGNING_ENABLED = enabled
            ms.REQUEST_SIGNING_SECRET = self.secret
            mw = RequestSigningMiddleware(get_response)
        mw.enabled = enabled
        mw.secret = self.secret.encode()
        return mw

    def _make_signature(self, method, path, timestamp, body=''):
        message = f"{method}{path}{timestamp}{body}"
        return hmac.new(
            self.secret.encode(), message.encode(), hashlib.sha256
        ).hexdigest()

    def test_disabled_signing_passes_through(self):
        mw = self._make_middleware(enabled=False)
        request = self.factory.get('/api/v1/products/')
        response = mw(request)
        self.assertEqual(response.status_code, 200)

    def test_excluded_path_passes_through(self):
        mw = self._make_middleware(enabled=True)
        request = self.factory.get('/api/health/')
        response = mw(request)
        self.assertEqual(response.status_code, 200)

    def test_missing_headers_returns_401(self):
        mw = self._make_middleware(enabled=True)
        request = self.factory.get('/api/v1/products/')
        response = mw(request)
        self.assertEqual(response.status_code, 401)

    def test_valid_signature_passes(self):
        mw = self._make_middleware(enabled=True)
        ts = str(int(time.time()))
        sig = self._make_signature('GET', '/api/v1/products/', ts)
        request = self.factory.get('/api/v1/products/')
        request.META['HTTP_X_SIGNATURE'] = sig
        request.META['HTTP_X_TIMESTAMP'] = ts
        response = mw(request)
        self.assertEqual(response.status_code, 200)

    def test_expired_timestamp_returns_401(self):
        mw = self._make_middleware(enabled=True)
        old_ts = str(int(time.time()) - 400)
        sig = self._make_signature('GET', '/api/v1/products/', old_ts)
        request = self.factory.get('/api/v1/products/')
        request.META['HTTP_X_SIGNATURE'] = sig
        request.META['HTTP_X_TIMESTAMP'] = old_ts
        response = mw(request)
        self.assertEqual(response.status_code, 401)
        import json
        data = json.loads(response.content)
        self.assertIn('expired', data['error'])

    def test_invalid_timestamp_format_returns_401(self):
        mw = self._make_middleware(enabled=True)
        request = self.factory.get('/api/v1/products/')
        request.META['HTTP_X_SIGNATURE'] = 'abc'
        request.META['HTTP_X_TIMESTAMP'] = 'not-a-number'
        response = mw(request)
        self.assertEqual(response.status_code, 401)
        import json
        data = json.loads(response.content)
        self.assertIn('Invalid', data['error'])

    def test_wrong_signature_returns_401(self):
        mw = self._make_middleware(enabled=True)
        ts = str(int(time.time()))
        request = self.factory.get('/api/v1/products/')
        request.META['HTTP_X_SIGNATURE'] = 'wrongsignature'
        request.META['HTTP_X_TIMESTAMP'] = ts
        response = mw(request)
        self.assertEqual(response.status_code, 401)
        import json
        data = json.loads(response.content)
        self.assertIn('Invalid request signature', data['error'])

    def test_is_excluded_returns_true_for_admin(self):
        from config.middleware import RequestSigningMiddleware
        mw = RequestSigningMiddleware(MagicMock())
        self.assertTrue(mw._is_excluded('/admin/users/'))

    def test_is_excluded_returns_false_for_api(self):
        from config.middleware import RequestSigningMiddleware
        mw = RequestSigningMiddleware(MagicMock())
        self.assertFalse(mw._is_excluded('/api/v1/products/'))


# ──────────────────────────────────────────────
# config/exceptions.py
# ──────────────────────────────────────────────

class TestCustomExceptionHandler(TestCase):

    def _get_mock_context(self):
        return {'view': MagicMock()}

    def test_handles_dict_error(self):
        from config.exceptions import custom_exception_handler
        from rest_framework.exceptions import ValidationError
        exc = ValidationError({'email': ['This field is required.']})
        context = self._get_mock_context()
        response = custom_exception_handler(exc, context)
        self.assertFalse(response.data['success'])
        self.assertIn('email', response.data['error'])

    def test_handles_non_field_errors(self):
        from config.exceptions import custom_exception_handler
        from rest_framework.exceptions import ValidationError
        exc = ValidationError({'non_field_errors': ['Invalid credentials.']})
        context = self._get_mock_context()
        response = custom_exception_handler(exc, context)
        self.assertFalse(response.data['success'])
        self.assertIn('Invalid credentials', response.data['error'])

    def test_handles_list_error(self):
        from config.exceptions import custom_exception_handler
        from rest_framework.exceptions import ValidationError
        exc = ValidationError(['error one', 'error two'])
        context = self._get_mock_context()
        response = custom_exception_handler(exc, context)
        self.assertFalse(response.data['success'])
        self.assertIn('error one', response.data['error'])

    def test_handles_not_found(self):
        from config.exceptions import custom_exception_handler
        from rest_framework.exceptions import NotFound
        exc = NotFound('Resource not found')
        context = self._get_mock_context()
        response = custom_exception_handler(exc, context)
        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.data['success'])
        self.assertIsNone(response.data['data'])
        self.assertIsNone(response.data['pagination'])

    def test_handles_unhandled_exception(self):
        from config.exceptions import custom_exception_handler
        exc = ValueError('something totally unexpected')
        context = self._get_mock_context()
        response = custom_exception_handler(exc, context)
        self.assertEqual(response.status_code, 500)
        self.assertFalse(response.data['success'])
        self.assertIn('unexpected error', response.data['error'])

    def test_success_response_helper(self):
        from config.exceptions import success_response
        response = success_response(data={'key': 'value'}, message='All good')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['success'])
        self.assertEqual(response.data['data'], {'key': 'value'})
        self.assertEqual(response.data['message'], 'All good')
        self.assertIsNone(response.data['error'])

    def test_success_response_with_pagination(self):
        from config.exceptions import success_response
        pagination = {'page': 1, 'total': 10}
        response = success_response(data=[], pagination=pagination, status_code=201)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['pagination'], pagination)

    def test_handles_string_error_detail(self):
        from config.exceptions import custom_exception_handler
        from rest_framework.exceptions import PermissionDenied
        exc = PermissionDenied('You shall not pass')
        context = self._get_mock_context()
        response = custom_exception_handler(exc, context)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(response.data['success'])


# ──────────────────────────────────────────────
# apps/users/managers.py
# ──────────────────────────────────────────────

class TestCustomUserManager(TestCase):

    def test_create_user_normalises_email(self):
        from apps.users.models import CustomUser
        user = CustomUser.objects.create_user(
            email='TEST@EXAMPLE.COM', password='pass123'
        )
        self.assertEqual(user.email, 'TEST@example.com')

    def test_create_user_no_email_raises(self):
        from apps.users.models import CustomUser
        with self.assertRaises(ValueError):
            CustomUser.objects.create_user(email='', password='pass123')

    def test_create_user_without_password(self):
        from apps.users.models import CustomUser
        user = CustomUser.objects.create_user(
            email=f'nopass_{uuid.uuid4().hex[:6]}@test.com'
        )
        self.assertIsNotNone(user.pk)

    def test_create_user_defaults(self):
        from apps.users.models import CustomUser
        user = CustomUser.objects.create_user(
            email=f'defaults_{uuid.uuid4().hex[:6]}@test.com',
            password='pass123'
        )
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_create_superuser(self):
        from apps.users.models import CustomUser
        user = CustomUser.objects.create_superuser(
            email=f'super_{uuid.uuid4().hex[:6]}@test.com',
            password='superpass123'
        )
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_verified)
        self.assertEqual(user.role, 'admin')

    def test_create_superuser_is_staff_false_raises(self):
        from apps.users.models import CustomUser
        with self.assertRaises(ValueError):
            CustomUser.objects.create_superuser(
                email=f'super_{uuid.uuid4().hex[:6]}@test.com',
                password='pass',
                is_staff=False
            )

    def test_create_superuser_is_superuser_false_raises(self):
        from apps.users.models import CustomUser
        with self.assertRaises(ValueError):
            CustomUser.objects.create_superuser(
                email=f'super_{uuid.uuid4().hex[:6]}@test.com',
                password='pass',
                is_superuser=False
            )

    def test_get_by_natural_key(self):
        from apps.users.models import CustomUser
        email = f'natural_{uuid.uuid4().hex[:6]}@test.com'
        CustomUser.objects.create_user(email=email, password='pass')
        user = CustomUser.objects.get_by_natural_key(email)
        self.assertEqual(user.email, email)


# ──────────────────────────────────────────────
# apps/users/permissions.py
# ──────────────────────────────────────────────

class TestPermissions(TestCase):

    def _make_request(self, role, is_authenticated=True, kyc_status='not_submitted'):
        request = MagicMock()
        request.user = MagicMock()
        request.user.is_authenticated = is_authenticated
        request.user.role = role
        request.user.kyc_status = kyc_status
        return request

    def test_is_buyer_allows_buyer(self):
        from apps.users.permissions import IsBuyer
        perm = IsBuyer()
        request = self._make_request('buyer')
        self.assertTrue(perm.has_permission(request, None))

    def test_is_buyer_blocks_seller(self):
        from apps.users.permissions import IsBuyer
        perm = IsBuyer()
        request = self._make_request('seller')
        self.assertFalse(perm.has_permission(request, None))

    def test_is_buyer_blocks_unauthenticated(self):
        from apps.users.permissions import IsBuyer
        perm = IsBuyer()
        request = self._make_request('buyer', is_authenticated=False)
        self.assertFalse(perm.has_permission(request, None))

    def test_is_seller_allows_seller(self):
        from apps.users.permissions import IsSeller
        perm = IsSeller()
        request = self._make_request('seller')
        self.assertTrue(perm.has_permission(request, None))

    def test_is_seller_blocks_buyer(self):
        from apps.users.permissions import IsSeller
        perm = IsSeller()
        request = self._make_request('buyer')
        self.assertFalse(perm.has_permission(request, None))

    def test_is_verified_seller_allows_approved(self):
        from apps.users.permissions import IsVerifiedSeller
        perm = IsVerifiedSeller()
        request = self._make_request('seller', kyc_status='approved')
        self.assertTrue(perm.has_permission(request, None))

    def test_is_verified_seller_blocks_pending(self):
        from apps.users.permissions import IsVerifiedSeller
        perm = IsVerifiedSeller()
        request = self._make_request('seller', kyc_status='pending')
        self.assertFalse(perm.has_permission(request, None))

    def test_is_verified_seller_blocks_buyer(self):
        from apps.users.permissions import IsVerifiedSeller
        perm = IsVerifiedSeller()
        request = self._make_request('buyer', kyc_status='approved')
        self.assertFalse(perm.has_permission(request, None))

    def test_is_admin_allows_admin(self):
        from apps.users.permissions import IsAdminUser
        perm = IsAdminUser()
        request = self._make_request('admin')
        self.assertTrue(perm.has_permission(request, None))

    def test_is_admin_blocks_seller(self):
        from apps.users.permissions import IsAdminUser
        perm = IsAdminUser()
        request = self._make_request('seller')
        self.assertFalse(perm.has_permission(request, None))

    def test_is_owner_or_admin_admin_always_allowed(self):
        from apps.users.permissions import IsOwnerOrAdmin
        perm = IsOwnerOrAdmin()
        request = self._make_request('admin')
        obj = MagicMock()
        self.assertTrue(perm.has_object_permission(request, None, obj))

    def test_is_owner_or_admin_obj_has_user(self):
        from apps.users.permissions import IsOwnerOrAdmin
        perm = IsOwnerOrAdmin()
        request = self._make_request('buyer')
        obj = MagicMock()
        obj.user = request.user
        self.assertTrue(perm.has_object_permission(request, None, obj))

    def test_is_owner_or_admin_obj_has_buyer(self):
        from apps.users.permissions import IsOwnerOrAdmin
        perm = IsOwnerOrAdmin()
        request = self._make_request('buyer')
        obj = MagicMock(spec=['buyer'])
        obj.buyer = request.user
        self.assertTrue(perm.has_object_permission(request, None, obj))

    def test_is_owner_or_admin_obj_has_seller(self):
        from apps.users.permissions import IsOwnerOrAdmin
        perm = IsOwnerOrAdmin()
        request = self._make_request('seller')
        obj = MagicMock(spec=['seller'])
        obj.seller = request.user
        self.assertTrue(perm.has_object_permission(request, None, obj))

    def test_is_owner_or_admin_obj_is_user(self):
        from apps.users.permissions import IsOwnerOrAdmin
        perm = IsOwnerOrAdmin()
        # Use real user so obj == request.user works correctly
        user = make_user(role='buyer')
        request = MagicMock()
        request.user = user
        request.user.role = 'buyer'
        # obj has no user/buyer/seller attrs so falls to final branch: obj == request.user
        from unittest.mock import MagicMock as MM
        obj = MM(spec=[])
        # obj != user so returns False — tests the final branch
        self.assertFalse(perm.has_object_permission(request, None, obj))

    def test_is_owner_or_admin_wrong_user_blocked(self):
        from apps.users.permissions import IsOwnerOrAdmin
        perm = IsOwnerOrAdmin()
        request = self._make_request('buyer')
        other_user = MagicMock()
        obj = MagicMock(spec=['user'])
        obj.user = other_user
        self.assertFalse(perm.has_object_permission(request, None, obj))

    def test_is_seller_owner_obj_has_seller(self):
        from apps.users.permissions import IsSellerOwner
        perm = IsSellerOwner()
        request = self._make_request('seller')
        obj = MagicMock(spec=['seller'])
        obj.seller = request.user
        self.assertTrue(perm.has_object_permission(request, None, obj))

    def test_is_seller_owner_obj_has_user(self):
        from apps.users.permissions import IsSellerOwner
        perm = IsSellerOwner()
        request = self._make_request('seller')
        obj = MagicMock(spec=['user'])
        obj.user = request.user
        self.assertTrue(perm.has_object_permission(request, None, obj))

    def test_is_seller_owner_wrong_seller_blocked(self):
        from apps.users.permissions import IsSellerOwner
        perm = IsSellerOwner()
        request = self._make_request('seller')
        obj = MagicMock(spec=['seller'])
        obj.seller = MagicMock()
        self.assertFalse(perm.has_object_permission(request, None, obj))

    def test_is_seller_owner_no_attr_blocked(self):
        from apps.users.permissions import IsSellerOwner
        perm = IsSellerOwner()
        request = self._make_request('seller')
        obj = MagicMock(spec=[])
        self.assertFalse(perm.has_object_permission(request, None, obj))


# ──────────────────────────────────────────────
# apps/notifications/serializers.py
# ──────────────────────────────────────────────

class TestNotificationSerializer(TestCase):

    def _make_notification(self, user=None):
        from apps.notifications.models import Notification
        if user is None:
            user = make_user(role='buyer')
        return Notification.objects.create(
            user=user,
            type='order_update',
            title='Your order shipped',
            body='Your order #123 has been shipped.',
            is_read=False,
            deep_link='/orders/123',
            metadata={'order_id': '123'},
        )

    def test_serializer_fields_present(self):
        from apps.notifications.serializers import NotificationSerializer
        notif = self._make_notification()
        data = NotificationSerializer(notif).data
        self.assertIn('id', data)
        self.assertIn('type', data)
        self.assertIn('title', data)
        self.assertIn('body', data)
        self.assertIn('is_read', data)
        self.assertIn('deep_link', data)
        self.assertIn('metadata', data)
        self.assertIn('created_at', data)

    def test_serializer_values(self):
        from apps.notifications.serializers import NotificationSerializer
        notif = self._make_notification()
        data = NotificationSerializer(notif).data
        self.assertEqual(data['title'], 'Your order shipped')
        self.assertEqual(data['type'], 'order_update')
        self.assertFalse(data['is_read'])

    def test_read_only_fields_not_writable(self):
        from apps.notifications.serializers import NotificationSerializer
        notif = self._make_notification()
        serializer = NotificationSerializer(
            notif,
            data={'id': 9999, 'type': 'changed', 'created_at': '2020-01-01'},
            partial=True
        )
        self.assertTrue(serializer.is_valid())
        updated = serializer.save()
        self.assertNotEqual(updated.id, 9999)
        self.assertEqual(updated.type, 'order_update')

    def test_serializer_many(self):
        from apps.notifications.serializers import NotificationSerializer
        user = make_user(role='buyer')
        self._make_notification(user)
        self._make_notification(user)
        from apps.notifications.models import Notification
        notifs = Notification.objects.filter(user=user)
        data = NotificationSerializer(notifs, many=True).data
        self.assertEqual(len(data), 2)


class TestUserModelMissingLines(TestCase):
    def test_is_admin_user(self):
        from apps.users.models import CustomUser
        u = CustomUser.objects.create_user(email=f'adm_{__import__("uuid").uuid4().hex[:6]}@t.com', password='X', role='admin')
        self.assertTrue(u.is_admin_user)
        u2 = CustomUser.objects.create_user(email=f'buy_{__import__("uuid").uuid4().hex[:6]}@t.com', password='X', role='buyer')
        self.assertFalse(u2.is_admin_user)

    def test_generate_totp_secret(self):
        from apps.users.models import CustomUser
        u = CustomUser.objects.create_user(email=f'otp_{__import__("uuid").uuid4().hex[:6]}@t.com', password='X')
        result = u.generate_totp_secret()
        self.assertIsNotNone(result)

    def test_verify_totp_no_secret(self):
        from apps.users.models import CustomUser
        u = CustomUser.objects.create_user(email=f'otp2_{__import__("uuid").uuid4().hex[:6]}@t.com', password='X')
        u.totp_secret = None
        self.assertFalse(u.verify_totp('123456'))

    def test_verify_totp_with_secret(self):
        import pyotp
        from apps.users.models import CustomUser
        u = CustomUser.objects.create_user(email=f'otp3_{__import__("uuid").uuid4().hex[:6]}@t.com', password='X')
        u.totp_secret = pyotp.random_base32()
        u.save()
        token = pyotp.TOTP(u.totp_secret).now()
        self.assertTrue(u.verify_totp(token))

    def test_enable_2fa(self):
        import pyotp
        from apps.users.models import CustomUser
        u = CustomUser.objects.create_user(email=f'2fa_{__import__("uuid").uuid4().hex[:6]}@t.com', password='X')
        u.totp_secret = pyotp.random_base32()
        u.save()
        token = pyotp.TOTP(u.totp_secret).now()
        result = u.enable_2fa(token)
        self.assertTrue(result)
        u.refresh_from_db()
        self.assertTrue(u.is_2fa_enabled)

    def test_get_kyc_signed_url_no_doc(self):
        from apps.users.models import CustomUser
        u = CustomUser.objects.create_user(email=f'kyc_{__import__("uuid").uuid4().hex[:6]}@t.com', password='X')
        self.assertIsNone(u.get_kyc_signed_url())

    def test_get_kyc_signed_url_with_doc(self):
        from apps.users.models import CustomUser
        from unittest.mock import patch, MagicMock
        u = CustomUser.objects.create_user(email=f'kyc2_{__import__("uuid").uuid4().hex[:6]}@t.com', password='X')
        u.kyc_document_url = 'kyc/test/doc.jpg'
        u.save()
        mock_s3 = MagicMock()
        mock_s3.generate_presigned_url.return_value = 'https://signed.url'
        with patch('boto3.client', return_value=mock_s3):
            result = u.get_kyc_signed_url()
        self.assertEqual(result, 'https://signed.url')

    def test_other_model_str_methods(self):
        from apps.users.models import CustomUser, UserAddress, UserDevice
        import uuid
        u = CustomUser.objects.create_user(email=f'str_{uuid.uuid4().hex[:6]}@t.com', password='X')
        addr = UserAddress.objects.create(user=u, label='Home', street='1 St', city='KHI', country='PK', postal_code='75000')
        self.assertIn('KHI', str(addr))
        dt = UserDevice.objects.create(user=u, fcm_token=f'tok_{uuid.uuid4().hex}', platform='android')
        self.assertIn('android', str(dt))
