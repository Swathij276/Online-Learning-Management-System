from django.db import migrations


def fix_superuser_roles(apps, schema_editor):
    CustomUser = apps.get_model('accounts', 'CustomUser')
    CustomUser.objects.filter(is_superuser=True).update(
        role='Principal',
        user_type='principal',
        is_teacher=False,
        is_student=False,
    )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0002_customuser_last_seen_alter_customuser_role_and_more'),
    ]

    operations = [
        migrations.RunPython(fix_superuser_roles, migrations.RunPython.noop),
    ]

