from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0008_order_shipping_address'),
    ]

    operations = [
        migrations.AddField(
            model_name='orderitem',
            name='options',
            field=models.CharField(blank=True, help_text='Size, colour and so on, as chosen.', max_length=200),
        ),
    ]
