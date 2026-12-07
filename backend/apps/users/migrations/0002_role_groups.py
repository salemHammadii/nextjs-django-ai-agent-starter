"""Create the two role groups (`admin`, `reader`)."""
from django.db import migrations

ROLE_GROUPS = ("admin", "reader")


def create_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    for name in ROLE_GROUPS:
        Group.objects.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    # Deleting groups on rollback could silently strip roles: keep them.
    operations = [migrations.RunPython(create_groups, migrations.RunPython.noop)]
