from django.db import migrations, models


def flag_to_status(apps, schema_editor):
    Order = apps.get_model('orders', 'Order')
    for order in Order.objects.filter(paid_flag=True):
        order.status = 'paid'
        # The old model kept no payment time; the last update is the closest record.
        order.paid_at = order.updated
        order.save(update_fields=['status', 'paid_at'])


def status_to_flag(apps, schema_editor):
    Order = apps.get_model('orders', 'Order')
    Order.objects.filter(status__in=['paid', 'shipped', 'delivered']).update(paid_flag=True)


class Migration(migrations.Migration):
    """Replace the paid/unpaid boolean with an order status, keeping paid orders paid."""

    dependencies = [
        ('orders', '0006_orderitem_product_name_protect'),
    ]

    operations = [
        migrations.RenameField(model_name='order', old_name='status', new_name='paid_flag'),
        migrations.AddField(
            model_name='order',
            name='status',
            field=models.CharField(
                choices=[('pending', 'Awaiting payment'), ('paid', 'Paid'), ('shipped', 'Shipped'),
                         ('delivered', 'Delivered'), ('cancelled', 'Cancelled')],
                db_index=True, default='pending', max_length=10,
            ),
        ),
        migrations.AddField(
            model_name='order',
            name='paid_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(flag_to_status, status_to_flag),
        migrations.RemoveField(model_name='order', name='paid_flag'),
    ]
