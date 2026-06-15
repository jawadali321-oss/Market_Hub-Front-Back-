"""
Cart helper: enforces one active cart per authenticated user.
Used by CartView instead of direct Cart.objects.get_or_create(user=...).
"""
from .models import Cart


def get_or_create_cart_for_user(user):
    """
    Return the single active cart for an authenticated user.
    Deactivates any duplicate active carts (shouldn't exist, but defensive).
    """
    carts = Cart.objects.filter(user=user, is_active=True).order_by('-created_at')
    if carts.exists():
        active = carts.first()
        # Deactivate stale duplicates (race-condition safety)
        carts.exclude(pk=active.pk).update(is_active=False)
        return active, False
    return Cart.objects.create(user=user, is_active=True), True


def get_or_create_cart_for_guest(session_key):
    """Return the single active guest cart for a session."""
    cart, created = Cart.objects.get_or_create(
        session_key=session_key,
        is_active=True,
        user=None,
    )
    return cart, created
