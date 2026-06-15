import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('orders', '0001_initial'),
    ]

    operations = [
        # ── Payment ───────────────────────────────────────────────────────────
        migrations.CreateModel(
            name='Payment',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('gateway', models.CharField(
                    choices=[('stripe', 'Stripe'), ('paypal', 'PayPal')],
                    max_length=10,
                )),
                ('gateway_ref', models.CharField(db_index=True, max_length=200, unique=True)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=12)),
                ('currency', models.CharField(max_length=3)),
                ('status', models.CharField(
                    choices=[
                        ('pending', 'Pending'), ('completed', 'Completed'),
                        ('failed', 'Failed'), ('refunded', 'Refunded'),
                    ],
                    default='pending', max_length=20,
                )),
                ('metadata', models.JSONField(default=dict)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('order', models.OneToOneField(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='payment', to='orders.order',
                )),
            ],
            options={'verbose_name': 'Payment'},
        ),
        migrations.AddIndex(
            model_name='payment',
            index=models.Index(fields=['gateway', 'status'], name='payments_pa_gateway_idx'),
        ),

        # ── Escrow ────────────────────────────────────────────────────────────
        migrations.CreateModel(
            name='Escrow',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=12)),
                ('currency', models.CharField(max_length=3)),
                ('status', models.CharField(
                    choices=[
                        ('held', 'Held'), ('released', 'Released'),
                        ('refunded', 'Refunded'),
                    ],
                    default='held', max_length=20,
                )),
                ('release_scheduled_at', models.DateTimeField(blank=True, null=True)),
                ('released_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('payment', models.OneToOneField(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='escrow', to='payments.payment',
                )),
                ('seller', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='escrows', to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={'verbose_name': 'Escrow'},
        ),

        # ── WebhookLog ────────────────────────────────────────────────────────
        migrations.CreateModel(
            name='WebhookLog',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('gateway', models.CharField(max_length=10)),
                ('event_type', models.CharField(max_length=100)),
                ('gateway_ref', models.CharField(db_index=True, max_length=200)),
                ('payload', models.JSONField(default=dict)),
                ('processed', models.BooleanField(default=False)),
                ('error', models.TextField(blank=True)),
                ('received_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'verbose_name': 'Webhook Log'},
        ),
        migrations.AlterUniqueTogether(
            name='webhooklog',
            unique_together={('gateway', 'event_type', 'gateway_ref')},
        ),
        migrations.AddIndex(
            model_name='webhooklog',
            index=models.Index(fields=['gateway', 'processed'], name='payments_we_gateway_processed_idx'),
        ),

        # ── Invoice ───────────────────────────────────────────────────────────
        migrations.CreateModel(
            name='Invoice',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('invoice_number', models.CharField(db_index=True, max_length=30, unique=True)),
                ('pdf_url', models.URLField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('order', models.OneToOneField(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='invoice', to='orders.order',
                )),
            ],
            options={'verbose_name': 'Invoice'},
        ),

        # ── InvoiceCounter ────────────────────────────────────────────────────
        migrations.CreateModel(
            name='InvoiceCounter',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('year', models.PositiveIntegerField(unique=True)),
                ('last_number', models.PositiveIntegerField(default=0)),
            ],
            options={'verbose_name': 'Invoice Counter'},
        ),

        # ── Payout ────────────────────────────────────────────────────────────
        migrations.CreateModel(
            name='Payout',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=12)),
                ('currency', models.CharField(max_length=3)),
                ('gateway', models.CharField(
                    choices=[('stripe', 'Stripe'), ('paypal', 'PayPal')],
                    max_length=10,
                )),
                ('gateway_ref', models.CharField(blank=True, max_length=200)),
                ('status', models.CharField(
                    choices=[
                        ('pending', 'Pending'), ('processing', 'Processing'),
                        ('completed', 'Completed'), ('failed', 'Failed'),
                    ],
                    default='pending', max_length=20,
                )),
                ('scheduled_date', models.DateField()),
                ('processed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('seller', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='payouts', to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                'verbose_name': 'Payout',
                'ordering': ['-created_at'],
            },
        ),
        migrations.AddIndex(
            model_name='payout',
            index=models.Index(fields=['seller', 'status'], name='payments_pa_seller_status_idx'),
        ),
    ]
