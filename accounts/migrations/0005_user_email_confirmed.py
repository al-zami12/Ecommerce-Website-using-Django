from django.db import migrations, models

HELP = 'They opened a link sent to this address. Needed before a first order.'


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0004_lowercase_emails'),
    ]

    operations = [
        # Added as True, so customers from before this rule can keep ordering...
        migrations.AddField(
            model_name='user',
            name='email_confirmed',
            field=models.BooleanField(default=True, help_text=HELP),
        ),
        # ...and False for everyone who signs up from now on.
        migrations.AlterField(
            model_name='user',
            name='email_confirmed',
            field=models.BooleanField(default=False, help_text=HELP),
        ),
    ]
