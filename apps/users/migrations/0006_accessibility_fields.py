from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0005_customuser_stripe_account_id'),
    ]

    operations = [
        migrations.AddField(
            model_name='customuser',
            name='font_size',
            field=models.CharField(
                choices=[('normal', 'Normal'), ('large', 'Large'), ('xlarge', 'Extra Large')],
                default='normal',
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name='customuser',
            name='high_contrast',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='customuser',
            name='screen_reader',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='customuser',
            name='reduce_motion',
            field=models.BooleanField(default=False),
        ),
    ]
