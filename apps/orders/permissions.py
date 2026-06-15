"""Order-specific permissions."""
from rest_framework.permissions import BasePermission


class IsOrderOwner(BasePermission):
    """Only the buyer who placed the order can access it."""
    message = 'You do not own this order.'

    def has_object_permission(self, request, view, obj):
        return obj.buyer == request.user


class IsOrderSeller(BasePermission):
    """Only a seller with items in the order can access it."""
    message = 'You are not a seller for this order.'

    def has_object_permission(self, request, view, obj):
        return obj.items.filter(seller_id=request.user.id).exists()
