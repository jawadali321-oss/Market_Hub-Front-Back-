"""
MarketHub RBAC Permissions.
IsAuthenticated, IsBuyer, IsSeller, IsAdminUser, IsOwnerOrAdmin, IsSellerOwner.
"""
from rest_framework.permissions import BasePermission, IsAuthenticated  # noqa


class IsBuyer(BasePermission):
    """Allows access only to users with buyer role."""
    message = 'Only buyers can perform this action.'

    def has_permission(self, request, view):
        return (
            request.user and
            request.user.is_authenticated and
            request.user.role == 'buyer'
        )


class IsSeller(BasePermission):
    """Allows access only to users with seller role."""
    message = 'Only sellers can perform this action.'

    def has_permission(self, request, view):
        return (
            request.user and
            request.user.is_authenticated and
            request.user.role == 'seller'
        )


class IsVerifiedSeller(BasePermission):
    """Allows access only to sellers with approved KYC."""
    message = 'Only KYC-verified sellers can perform this action.'

    def has_permission(self, request, view):
        return (
            request.user and
            request.user.is_authenticated and
            request.user.role == 'seller' and
            request.user.kyc_status == 'approved'
        )


class IsAdminUser(BasePermission):
    """Allows access only to admin users."""
    message = 'Only administrators can perform this action.'

    def has_permission(self, request, view):
        return (
            request.user and
            request.user.is_authenticated and
            request.user.role == 'admin'
        )


class IsOwnerOrAdmin(BasePermission):
    """Allows access to object owner or admins."""
    message = 'You do not have permission to access this resource.'

    def has_object_permission(self, request, view, obj):
        if request.user.role == 'admin':
            return True
        if hasattr(obj, 'user'):
            return obj.user == request.user
        if hasattr(obj, 'buyer'):
            return obj.buyer == request.user
        if hasattr(obj, 'seller'):
            return obj.seller == request.user
        return obj == request.user


# Alias used by some views
IsOwner = IsOwnerOrAdmin


class IsSellerOwner(BasePermission):
    """Allows sellers to access only their own resources."""
    message = 'You can only manage your own resources.'

    def has_object_permission(self, request, view, obj):
        if hasattr(obj, 'seller'):
            return obj.seller == request.user
        if hasattr(obj, 'user'):
            return obj.user == request.user
        return False
