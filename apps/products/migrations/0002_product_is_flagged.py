"""Add is_flagged field to Product for content moderation."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='product',
            name='is_flagged',
            field=models.BooleanField(default=False, db_index=True),
        ),
    ]
