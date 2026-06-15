from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('orders', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='PromoBanner',
            fields=[
                ('id',        models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('title',     models.CharField(max_length=200)),
                ('image_url', models.URLField()),
                ('link_url',  models.URLField(blank=True)),
                ('is_active', models.BooleanField(default=True)),
                ('starts_at', models.DateTimeField(blank=True, null=True)),
                ('ends_at',   models.DateTimeField(blank=True, null=True)),
                ('variant',   models.CharField(default='A', max_length=1)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'verbose_name': 'Promo Banner', 'ordering': ['-created_at']},
        ),
        migrations.CreateModel(
            name='Dispute',
            fields=[
                ('id',            models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('reason',        models.TextField()),
                ('evidence_urls', models.JSONField(default=list)),
                ('status',        models.CharField(choices=[('open', 'Open'), ('resolved', 'Resolved'), ('closed', 'Closed')], default='open', max_length=20)),
                ('admin_notes',   models.TextField(blank=True)),
                ('resolved_at',   models.DateTimeField(blank=True, null=True)),
                ('created_at',    models.DateTimeField(auto_now_add=True)),
                ('order',      models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='disputes',        to='orders.order')),
                ('raised_by',  models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='disputes_raised', to=settings.AUTH_USER_MODEL)),
            ],
            options={'verbose_name': 'Dispute', 'ordering': ['-created_at']},
        ),
    ]
