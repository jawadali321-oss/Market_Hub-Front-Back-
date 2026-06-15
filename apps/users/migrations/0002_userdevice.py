"""Add UserDevice model for FCM push token storage."""
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='UserDevice',
            fields=[
                ('id', models.BigAutoField(
                    auto_created=True, primary_key=True, serialize=False
                )),
                ('fcm_token', models.CharField(max_length=500, unique=True)),
                ('platform', models.CharField(
                    choices=[
                        ('android', 'Android'),
                        ('ios', 'iOS'),
                        ('web', 'Web'),
                    ],
                    default='android',
                    max_length=10,
                )),
                ('device_id', models.CharField(blank=True, max_length=200)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('user', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='devices',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={'verbose_name': 'User Device'},
        ),
        migrations.AddIndex(
            model_name='userdevice',
            index=models.Index(
                fields=['user', 'is_active'],
                name='users_device_user_active_idx',
            ),
        ),
    ]
