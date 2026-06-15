"""
BUG-2 FIX migration: allow Payment.order to be NULL temporarily so that
PayPal get_or_create can insert the Payment row before the Order is linked.
The order field is populated immediately after the insert via payment.save().
"""
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('payments', '0004_apple_google_pay_wallet_support'),
        ('orders', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='payment',
            name='order',
            field=models.OneToOneField(
                null=True,
                blank=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='payment',
                to='orders.order',
            ),
        ),
    ]
