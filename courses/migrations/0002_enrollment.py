# Migration 0002_enrollment (no-op as Enrollment is created in 0001_initial)

from django.conf import settings
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('courses', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # Enrollment model is created in 0001_initial
    ]
