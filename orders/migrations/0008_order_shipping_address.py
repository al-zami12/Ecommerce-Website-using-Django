from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0007_order_status_choices'),
    ]

    operations = [
        migrations.AddField(model_name='order', name='ship_name',
                            field=models.CharField(blank=True, max_length=100, verbose_name='recipient name')),
        migrations.AddField(model_name='order', name='ship_phone',
                            field=models.CharField(blank=True, max_length=20, verbose_name='phone number')),
        migrations.AddField(model_name='order', name='ship_line1',
                            field=models.CharField(blank=True, max_length=200, verbose_name='address line 1')),
        migrations.AddField(model_name='order', name='ship_line2',
                            field=models.CharField(blank=True, max_length=200, verbose_name='address line 2')),
        migrations.AddField(model_name='order', name='ship_city',
                            field=models.CharField(blank=True, max_length=100, verbose_name='city')),
        migrations.AddField(model_name='order', name='ship_postal_code',
                            field=models.CharField(blank=True, max_length=20, verbose_name='postal code')),
        migrations.AddField(model_name='order', name='ship_country',
                            field=models.CharField(blank=True, max_length=100, verbose_name='country')),
    ]
