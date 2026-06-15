from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Notification',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('type', models.CharField(choices=[
                    ('ORDER_PLACED', 'Order Placed'), ('ORDER_CONFIRMED', 'Order Confirmed'),
                    ('ORDER_SHIPPED', 'Order Shipped'), ('ORDER_DELIVERED', 'Order Delivered'),
                    ('ORDER_CANCELLED', 'Order Cancelled'), ('RETURN_REQUESTED', 'Return Requested'),
                    ('REFUND_PROCESSED', 'Refund Processed'), ('LOW_STOCK_ALERT', 'Low Stock Alert'),
                    ('PAYOUT_PROCESSED', 'Payout Processed'), ('KYC_APPROVED', 'KYC Approved'),
                    ('KYC_REJECTED', 'KYC Rejected'), ('REVIEW_REPLY', 'Review Reply'),
                    ('PROMO_ANNOUNCEMENT', 'Promo Announcement'),
                ], max_length=30)),
                ('title',     models.CharField(max_length=200)),
                ('body',      models.TextField()),
                ('is_read',   models.BooleanField(db_index=True, default=False)),
                ('deep_link', models.CharField(blank=True, max_length=500)),
                ('metadata',  models.JSONField(default=dict)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='notifications',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={'verbose_name': 'Notification', 'ordering': ['-created_at']},
        ),
        migrations.AddIndex(
            model_name='notification',
            index=models.Index(fields=['user', 'is_read'], name='notif_user_read_idx'),
        ),
    ]
