from django.core.management.base import BaseCommand

from management.models import AccessPermission, UiModule, PermissionRole


MODULES = [
    ('dashboard', 'Dashboard'),
    ('employees', 'Employees'),
    ('attendance', 'Attendance'),
    ('shifts', 'Shifts'),
    ('leaves', 'Leaves'),
    ('overtime', 'Overtime'),
    ('holidays', 'Holidays'),
    ('payroll', 'Payroll'),
    ('activities', 'Activities'),
    ('users', 'Users'),
    ('reports', 'Reports'),
    ('auth', 'Account'),
    ('notifications', 'Notifications'),
]

PERMISSIONS = {
    'dashboard': {'view': 'View dashboard'},
    'employees': {
        'view': 'View employees', 'create': 'Create employees',
        'update': 'Update employees', 'deactivate': 'Deactivate employees',
        'documents_view': 'View employee documents', 'documents_manage': 'Manage employee documents',
        'calculate_payout': 'Calculate employee payout', 'attendance_report': 'View employee attendance report',
        'detailed_logs': 'View employee detailed logs', 'active_employees': 'View active employees',
        'employee_stats': 'View employee statistics', 'relatives': 'Manage employee relatives',
        'assign_shift': 'Assign employee shift', 'salary': 'Manage employee salary',
        'shift_history': 'View employee shift history', 'documents': 'Manage employee documents',
        'document_detail': 'Edit or delete employee document', 'document_download': 'Download employee document',
        'change_password': 'Change employee password',
    },
    'attendance': {
        'view': 'View attendance', 'create': 'Create attendance', 'update': 'Update attendance',
        'delete': 'Delete attendance', 'approve_late': 'Approve or reject late arrivals',
        'pending_late_approvals': 'View pending late decisions',
        'reject_late': 'Reject late arrival',
        'export_excel': 'Export attendance', 'export_payout': 'Export attendance payout',
        'daily_report': 'View daily attendance report', 'weekly_report': 'View weekly attendance report',
        'monthly_report': 'View monthly attendance report', 'employee_logs': 'View attendance employee logs',
        'mark_absent': 'Mark employees absent', 'check_in': 'Create biometric check-in',
        'auto_attendance': 'Run automatic attendance',
    },
    'shifts': {
        'view': 'View shifts', 'create': 'Create shifts', 'update': 'Update shifts',
        'assign': 'Assign shifts', 'delete': 'Delete shifts',
    },
    'leaves': {
        'view': 'View leaves', 'create': 'Create leave', 'update': 'Update leaves',
        'approve': 'Approve leave', 'reject': 'Reject leave', 'delete': 'Delete leave',
        'pending_approvals': 'View pending leave approvals', 'employee_leaves': 'View employee leaves',
    },
    'overtime': {
        'view': 'View overtime', 'create': 'Create overtime', 'update': 'Update overtime',
        'approve': 'Approve overtime', 'reject': 'Reject overtime', 'delete': 'Delete overtime',
    },
    'holidays': {
        'view': 'View holidays', 'create': 'Create holidays', 'update': 'Update holidays', 'delete': 'Delete holidays',
    },
    'payroll': {'view': 'View payroll', 'manage': 'Manage payroll'},
    'activities': {
        'view': 'View activity logs', 'summary': 'View activity summary', 'categories': 'View activity categories',
    },
    'users': {
        'view': 'View users', 'manage': 'Manage users', 'roles_manage': 'Manage roles',
        'admins': 'View administrators', 'managers': 'View managers', 'change_password': 'Change user password',
    },
    'reports': {'view': 'View comprehensive reports'},
    'auth': {'change_password': 'Change own password'},
    'notifications': {'view': 'View notifications'},
}

# Basic attendance operations are part of the default operational roles and do
# not need administrators to grant them manually for each role.
BASELINE_ROLE_PERMISSIONS = {
    'Administrator': '*',
    'Manager': {
        'dashboard.view',
        'employees.view',
        'attendance.view',
        'attendance.create',
        'attendance.check_in',
        'shifts.view',
        'leaves.view',
        'overtime.view',
        'holidays.view',
    },
}

DEPRECATED_PERMISSION_SLUGS = {'attendance.biometric_view'}


class Command(BaseCommand):
    help = 'Create or synchronize the FDPP UI module and permission catalog.'

    def handle(self, *args, **options):
        created_modules = 0
        updated_modules = 0
        created_permissions = 0
        updated_permissions = 0
        deactivated_permissions = 0
        auto_granted = 0

        for sort_order, (key, name) in enumerate(MODULES):
            module, created = UiModule.objects.get_or_create(
                key=key,
                defaults={'name': name, 'sort_order': sort_order, 'is_active': True},
            )
            if created:
                created_modules += 1
            else:
                fields = []
                if module.name != name:
                    module.name = name
                    fields.append('name')
                if module.sort_order != sort_order:
                    module.sort_order = sort_order
                    fields.append('sort_order')
                if fields:
                    module.save(update_fields=fields)
                    updated_modules += 1

            for code, label in PERMISSIONS.get(key, {}).items():
                slug = f'{key}.{code}'
                permission, created = AccessPermission.objects.get_or_create(
                    slug=slug,
                    defaults={'module': module, 'display_name': label, 'is_active': True},
                )
                if created:
                    created_permissions += 1
                else:
                    fields = []
                    if permission.module_id != module.id:
                        permission.module = module
                        fields.append('module')
                    if permission.display_name != label:
                        permission.display_name = label
                        fields.append('display_name')
                    if fields:
                        permission.save(update_fields=fields)
                        updated_permissions += 1

        for slug in DEPRECATED_PERMISSION_SLUGS:
            permission = AccessPermission.objects.filter(slug=slug).first()
            if permission and permission.is_active:
                permission.is_active = False
                permission.save(update_fields=['is_active'])
                deactivated_permissions += 1
            if permission:
                for role in PermissionRole.objects.filter(permissions=permission):
                    role.permissions.remove(permission)
                for access in permission.user_grants.all():
                    access.extra_permissions.remove(permission)
                for access in permission.user_denials.all():
                    access.denied_permissions.remove(permission)

        for role_name, grants in BASELINE_ROLE_PERMISSIONS.items():
            role = PermissionRole.objects.filter(name=role_name).first()
            if not role:
                continue
            if grants == '*':
                role.permissions.add(*AccessPermission.objects.filter(is_active=True))
                role.allowed_modules.add(*UiModule.objects.filter(is_active=True))
                continue
            baseline = AccessPermission.objects.filter(slug__in=grants, is_active=True)
            before = role.permissions.count()
            role.permissions.add(*baseline)
            role.allowed_modules.add(*UiModule.objects.filter(permissions__in=baseline).distinct())
            auto_granted += max(role.permissions.count() - before, 0)

        self.stdout.write(self.style.SUCCESS(
            f'Permission catalog synchronized: {created_modules} module(s) created, '
            f'{updated_modules} updated, {created_permissions} permission(s) created, '
            f'{updated_permissions} updated, {deactivated_permissions} deprecated permission(s) deactivated; '
            f'{auto_granted} baseline permission(s) granted to the Manager role.'
        ))
