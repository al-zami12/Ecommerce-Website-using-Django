from django.db import migrations

import accounts.fields


def lowercase_emails(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    for pk, email in User.objects.values_list('pk', 'email'):
        if email == email.lower():
            continue
        if User.objects.filter(email=email.lower()).exists():
            # Two accounts for one address: which to keep is a person's decision.
            print(f'\n  Left account {pk} alone: another account already has its email address in lower case. '
                  'It cannot log in until you give it a different address in the admin, or delete it.')
            continue
        User.objects.filter(pk=pk).update(email=email.lower())


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0003_attemptcount'),
    ]

    operations = [
        migrations.AlterField(
            model_name='user',
            name='email',
            field=accounts.fields.LowercaseEmailField(max_length=100, unique=True),
        ),
        migrations.RunPython(lowercase_emails, migrations.RunPython.noop),
    ]
