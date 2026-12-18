from django.db import migrations


def seed_notifications(apps, schema_editor):
    Module = apps.get_model('management', 'UiModule')
    Permission = apps.get_model('management', 'AccessPermission')
    Role = apps.get_model('management', 'PermissionRole')
    module, _ = Module.objects.get_or_create(
        key='notifications', defaults={'name': 'Notifications', 'sort_order': 12}
    )
    permission, _ = Permission.objects.get_or_create(
        slug='notifications.view', module=module,
        defaults={'display_name': 'View notifications', 'is_active': True},
    )
    admin_role = Role.objects.filter(name='Administrator').first()
    if admin_role:
        admin_role.allowed_modules.add(module)
        admin_role.permissions.add(permission)


class Migration(migrations.Migration):
    dependencies = [('management', '0021_notification')]
    operations = [migrations.RunPython(seed_notifications, migrations.RunPython.noop)]
