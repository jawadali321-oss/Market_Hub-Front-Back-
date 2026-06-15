"""
Django signals for the users app.
Auto-create SellerProfile when a seller registers.
"""
import logging
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import CustomUser, SellerProfile

logger = logging.getLogger(__name__)


@receiver(post_save, sender=CustomUser)
def create_seller_profile(sender, instance, created, **kwargs):
    """Auto-create SellerProfile when a seller account is created."""
    if created and instance.role == 'seller':
        SellerProfile.objects.get_or_create(
            user=instance,
            defaults={'store_name': f"{instance.display_name or instance.email.split('@')[0]}'s Store"}
        )
        logger.info('Seller profile created for user %s', instance.id)
