from django.db import migrations


ENDPOINT_ACTIONS = {
    'employees': [
        'calculate_payout', 'attendance_report', 'detailed_logs', 'active_employees',
        'employee_stats', 'relatives', 'assign_shift', 'salary', 'shift_history',
        'documents', 'document_detail', 'document_download', 'change_password',
    ],
    'attendance': [
        'pending_late_approvals', 'approve_late', 'reject_late', 'export_excel',
        'export_payout', 'daily_report', 'weekly_report', 'monthly_report',
        'employee_logs', 'mark_absent', 'check_in', 'auto_attendance',
    ],
    'leaves': ['approve', 'reject', 'pending_approvals', 'employee_leaves'],
    'overtime': ['approve', 'reject'],
    'activities': ['summary', 'categories'],
    'users': ['admins', 'managers', 'change_password'],
    'auth': ['change_password'],
}


def seed_endpoint_permissions(apps, schema_editor):
    Module = apps.get_model('management', 'UiModule')
    Permission = apps.get_model('management', 'AccessPermission')
    reports, _ = Module.objects.get_or_create(
        key='reports', defaults={'name': 'Reports', 'sort_order': 10}
    )
    Permission.objects.get_or_create(
        slug='reports.view', module=reports,
        defaults={'display_name': 'View reports'},
    )
    auth, _ = Module.objects.get_or_create(
        key='auth', defaults={'name': 'Account', 'sort_order': 11}
    )
    Permission.objects.get_or_create(
        slug='auth.change_password', module=auth,
        defaults={'display_name': 'Change own password'},
    )
    for module_key, actions in ENDPOINT_ACTIONS.items():
        module = Module.objects.get(key=module_key)
        for action in actions:
            Permission.objects.get_or_create(
                slug=f'{module_key}.{action}', module=module,
                defaults={'display_name': action.replace('_', ' ').title()},
            )


class Migration(migrations.Migration):
    dependencies = [('management', '0018_alter_activitylog_action_type')]
    operations = [migrations.RunPython(seed_endpoint_permissions, migrations.RunPython.noop)]
