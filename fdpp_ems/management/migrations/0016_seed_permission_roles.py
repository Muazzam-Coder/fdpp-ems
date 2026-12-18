from django.db import migrations


MODULES = [
    ('dashboard', 'Dashboard'), ('employees', 'Employees'), ('attendance', 'Attendance'),
    ('shifts', 'Shifts'), ('leaves', 'Leaves'), ('overtime', 'Overtime'),
    ('holidays', 'Holidays'), ('payroll', 'Payroll'), ('activities', 'Activities'),
    ('users', 'Users'),
]
PERMISSIONS = {
    'dashboard': [('view', 'View dashboard')],
    'employees': [('view', 'View employees'), ('create', 'Create employees'), ('update', 'Update employees'), ('deactivate', 'Deactivate employees'), ('documents_view', 'View employee documents'), ('documents_manage', 'Manage employee documents')],
    'attendance': [('view', 'View attendance'), ('create', 'Create attendance'), ('update', 'Update attendance'), ('delete', 'Delete attendance'), ('approve_late', 'Approve late arrivals'), ('biometric_view', 'View biometric attendance')],
    'shifts': [('view', 'View shifts'), ('create', 'Create shifts'), ('update', 'Update shifts'), ('assign', 'Assign shifts'), ('delete', 'Delete shifts')],
    'leaves': [('view', 'View leaves'), ('create', 'Create leave'), ('update', 'Update leaves'), ('approve', 'Approve leave'), ('reject', 'Reject leave'), ('delete', 'Delete leaves')],
    'overtime': [('view', 'View overtime'), ('create', 'Create overtime'), ('update', 'Update overtime'), ('approve', 'Approve overtime'), ('reject', 'Reject overtime'), ('delete', 'Delete overtime')],
    'holidays': [('view', 'View holidays'), ('create', 'Create holidays'), ('update', 'Update holidays'), ('delete', 'Delete holidays')],
    'payroll': [('view', 'View payroll'), ('manage', 'Manage payroll')],
    'activities': [('view', 'View activity logs')],
    'users': [('view', 'View users'), ('manage', 'Manage users'), ('roles_manage', 'Manage roles')],
}


def seed(apps, schema_editor):
    Module = apps.get_model('management', 'UiModule')
    Permission = apps.get_model('management', 'AccessPermission')
    Role = apps.get_model('management', 'PermissionRole')
    AccessLevel = apps.get_model('management', 'UserAccessLevel')
    for order, (key, name) in enumerate(MODULES):
        module, _ = Module.objects.get_or_create(key=key, defaults={'name': name, 'sort_order': order})
        for action, label in PERMISSIONS[key]:
            Permission.objects.get_or_create(
                slug=f'{key}.{action}', module=module,
                defaults={'display_name': label},
            )

    admin_role, _ = Role.objects.get_or_create(name='Administrator', defaults={'is_system': True})
    manager_role, _ = Role.objects.get_or_create(name='Manager', defaults={'is_system': True})
    all_modules = Module.objects.all()
    admin_role.allowed_modules.set(all_modules)
    admin_role.permissions.set(Permission.objects.all())
    manager_module_keys = ['dashboard', 'employees', 'attendance', 'shifts', 'leaves', 'overtime', 'holidays']
    manager_role.allowed_modules.set(Module.objects.filter(key__in=manager_module_keys))
    # Managers can create records and view operational data, but cannot edit staff,
    # access users, approve leaves/late arrivals, or manage payroll/activities.
    manager_slugs = [
        'dashboard.view', 'employees.view', 'employees.create',
        'attendance.view', 'attendance.create',
        'shifts.view', 'shifts.create', 'shifts.assign',
        'leaves.view', 'leaves.create',
        'overtime.view', 'overtime.create',
        'holidays.view', 'holidays.create',
    ]
    manager_role.permissions.set(Permission.objects.filter(slug__in=manager_slugs))
    manager_role.default_module = Module.objects.filter(key='dashboard').first()
    manager_role.save()
    admin_role.default_module = Module.objects.filter(key='dashboard').first()
    admin_role.save()

    for access in AccessLevel.objects.select_related('user').all():
        role = admin_role if access.role == 'admin' or access.user.is_superuser else manager_role
        access.permission_role = role
        # Existing late approval flags must not grant the newly prohibited manager permission.
        access.can_approve_late = False
        access.save(update_fields=['permission_role', 'can_approve_late'])


class Migration(migrations.Migration):
    dependencies = [('management', '0015_accesspermission_uimodule_permissionrole_and_more')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
