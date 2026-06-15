"""
Migration: BUG-05 + BUG-06 fixes
  - Cart.user: OneToOneField -> ForeignKey + add is_active field
  - ReturnRequest.order: OneToOneField -> ForeignKey
"""
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0002_rename_order_buyer_status_idx_orders_orde_buyer_i_4389c9_idx_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # BUG-05: Change Cart.user to ForeignKey and add is_active
        migrations.AddField(
            model_name='cart',
            name='is_active',
            field=models.BooleanField(default=True, db_index=True),
        ),
        migrations.AlterField(
            model_name='cart',
            name='user',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='carts',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        # Add indexes for new fields
        migrations.AddIndex(
            model_name='cart',
            index=models.Index(fields=['user', 'is_active'], name='orders_cart_user_active_idx'),
        ),
        migrations.AddIndex(
            model_name='cart',
            index=models.Index(fields=['session_key', 'is_active'], name='orders_cart_session_active_idx'),
        ),
        # BUG-06: Change ReturnRequest.order to ForeignKey
        migrations.AlterField(
            model_name='returnrequest',
            name='order',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='return_requests',
                to='orders.order',
            ),
        ),
    ]
