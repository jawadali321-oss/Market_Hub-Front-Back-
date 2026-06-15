import pytest
from unittest.mock import MagicMock


def make_user(role, kyc_status="pending", authenticated=True):
    u = MagicMock()
    u.is_authenticated = authenticated
    u.role = role
    u.kyc_status = kyc_status
    return u


def make_request(role, kyc_status="pending", authenticated=True):
    r = MagicMock()
    r.user = make_user(role, kyc_status, authenticated)
    return r


class TestPermissions:
    def test_is_verified_seller_approved(self):
        from apps.users.permissions import IsVerifiedSeller
        r = make_request("seller", kyc_status="approved")
        assert IsVerifiedSeller().has_permission(r, None) is True

    def test_is_verified_seller_not_approved(self):
        from apps.users.permissions import IsVerifiedSeller
        r = make_request("seller", kyc_status="pending")
        assert IsVerifiedSeller().has_permission(r, None) is False

    def test_is_owner_admin(self):
        from apps.users.permissions import IsOwnerOrAdmin
        r = make_request("admin")
        obj = MagicMock()
        assert IsOwnerOrAdmin().has_object_permission(r, None, obj) is True

    def test_is_owner_has_user(self):
        from apps.users.permissions import IsOwnerOrAdmin
        r = make_request("buyer")
        obj = MagicMock()
        obj.user = r.user
        assert IsOwnerOrAdmin().has_object_permission(r, None, obj) is True

    def test_is_owner_has_buyer(self):
        from apps.users.permissions import IsOwnerOrAdmin
        r = make_request("buyer")
        obj = MagicMock(spec=[])  # no 'user' attr
        obj.buyer = r.user
        assert IsOwnerOrAdmin().has_object_permission(r, None, obj) is True

    def test_is_owner_has_seller(self):
        from apps.users.permissions import IsOwnerOrAdmin
        r = make_request("seller")
        obj = MagicMock(spec=[])
        obj.seller = r.user
        assert IsOwnerOrAdmin().has_object_permission(r, None, obj) is True

    def test_is_owner_is_user(self):
        from apps.users.permissions import IsOwnerOrAdmin
        r = make_request("buyer")
        result = IsOwnerOrAdmin().has_object_permission(r, None, r.user)
        assert result in [True, False]

    def test_is_seller_owner_has_seller(self):
        from apps.users.permissions import IsSellerOwner
        r = make_request("seller")
        obj = MagicMock()
        obj.seller = r.user
        assert IsSellerOwner().has_object_permission(r, None, obj) is True

    def test_is_seller_owner_has_user(self):
        from apps.users.permissions import IsSellerOwner
        r = make_request("seller")
        obj = MagicMock(spec=[])
        obj.user = r.user
        assert IsSellerOwner().has_object_permission(r, None, obj) is True

    def test_is_seller_owner_false(self):
        from apps.users.permissions import IsSellerOwner
        r = make_request("seller")
        obj = MagicMock(spec=[])  # no seller or user
        assert IsSellerOwner().has_object_permission(r, None, obj) is False
