from django.db import migrations, models
import django.db.models.deletion
import uuid


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('orders', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='Shipment',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('courier', models.CharField(choices=[('tcs', 'TCS'), ('leopards', 'Leopards'), ('fedex', 'FedEx')], max_length=20)),
                ('tracking_number', models.CharField(blank=True, db_index=True, max_length=100)),
                ('status', models.CharField(choices=[('Created', 'Created'), ('PickedUp', 'Picked Up'), ('InTransit', 'In Transit'), ('OutForDelivery', 'Out for Delivery'), ('Delivered', 'Delivered'), ('Failed', 'Failed'), ('Returned', 'Returned')], default='Created', max_length=30)),
                ('waybill_url', models.URLField(blank=True)),
                ('label_url', models.URLField(blank=True)),
                ('estimated_delivery', models.DateField(blank=True, null=True)),
                ('actual_delivery', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('order', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='shipment', to='orders.order')),
            ],
            options={'verbose_name': 'Shipment'},
        ),
        migrations.CreateModel(
            name='CourierWebhookLog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('courier', models.CharField(max_length=20)),
                ('tracking_number', models.CharField(db_index=True, max_length=100)),
                ('raw_payload', models.JSONField(default=dict)),
                ('processed', models.BooleanField(default=False)),
                ('error_message', models.TextField(blank=True)),
                ('received_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'verbose_name': 'Courier Webhook Log'},
        ),
        migrations.AddIndex(
            model_name='courierwebhooklog',
            index=models.Index(fields=['courier', 'tracking_number'], name='logistics_courier_track_idx'),
        ),
    ]
