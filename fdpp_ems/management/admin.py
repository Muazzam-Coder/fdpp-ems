from django.contrib import admin
from .models import (
    Employee, Attendance, PaidLeave, Shift, UserAccessLevel, EmployeeShiftHistory,
    Holiday, Overtime, Salary, UiModule, AccessPermission, PermissionRole,
)


@admin.register(UserAccessLevel)
class UserAccessLevelAdmin(admin.ModelAdmin):
    list_display = ['user', 'permission_role', 'extra_permission_count', 'denied_permission_count', 'created_at']
    list_filter = ['permission_role', 'created_at']
    search_fields = ['user__username', 'user__email', 'permission_role__name']
    readonly_fields = ['created_at', 'updated_at']
    autocomplete_fields = ['user', 'permission_role']
    filter_horizontal = ['extra_permissions', 'denied_permissions']
    
    fieldsets = (
        ('User', {
            'fields': ['user']
        }),
        ('Access Level', {
            'fields': ['permission_role', 'extra_permissions', 'denied_permissions']
        }),
        ('Timestamps', {
            'fields': ['created_at', 'updated_at'],
            'classes': ['collapse']
        }),
    )

    @admin.display(description='Extra permissions')
    def extra_permission_count(self, obj):
        return obj.extra_permissions.count()

    @admin.display(description='Denied permissions')
    def denied_permission_count(self, obj):
        return obj.denied_permissions.count()


@admin.register(UiModule)
class UiModuleAdmin(admin.ModelAdmin):
    list_display = ['key', 'name', 'is_active', 'sort_order']
    list_filter = ['is_active']
    search_fields = ['key', 'name']
    ordering = ['sort_order', 'name']


@admin.register(AccessPermission)
class AccessPermissionAdmin(admin.ModelAdmin):
    list_display = ['slug', 'display_name', 'module', 'is_active']
    list_filter = ['module', 'is_active']
    search_fields = ['slug', 'display_name', 'module__name']
    autocomplete_fields = ['module']


@admin.register(PermissionRole)
class PermissionRoleAdmin(admin.ModelAdmin):
    list_display = ['name', 'default_module', 'is_system', 'updated_at']
    list_filter = ['is_system', 'allowed_modules']
    search_fields = ['name']
    autocomplete_fields = ['default_module']
    filter_horizontal = ['allowed_modules', 'permissions']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ['emp_id', 'name', 'email', 'gender', 'calculated_age', 'education', 'show_pic', 'use_same_photo', 'designation', 'current_shift', 'weekly_off_day', 'status', 'date_joined']
    list_filter = ['status', 'gender', 'show_pic', 'designation', 'current_shift', 'date_joined']
    search_fields = ['emp_id', 'name', 'email', 'designation', 'CNIC', 'phone']
    readonly_fields = ['emp_id', 'last_modified', 'age', 'calculated_age']

    @admin.display(description='Age')
    def calculated_age(self, obj):
        return obj.calculated_age
    fieldsets = (
        ('Employee ID', {
            'fields': ['emp_id']
        }),
        ('Personal Information', {
            'fields': ['name', 'email', 'gender', 'dob', 'calculated_age', 'education', 'designation', 'profile_img', 'display_img', 'use_same_photo', 'show_pic', 'address', 'phone', 'CNIC']
        }),
        ('Emergency Contact', {
            'fields': ['relative', 'r_phone', 'r_address']
        }),
        ('Shift Information', {
            'fields': ['current_shift', 'weekly_off_day']
        }),
        ('Financial Information', {
            'fields': ['salary', 'hourly_rate']
        }),
        ('Status & Dates', {
            'fields': ['status', 'date_joined', 'last_modified']
        }),
    )


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ['date', 'employee', 'check_in', 'check_out', 'total_hours', 'status', 'late_approved']
    list_filter = ['date', 'status', 'employee__current_shift']
    search_fields = ['employee__emp_id', 'employee__name']
    readonly_fields = [
        'total_hours', 'overtime_hours', 'is_late', 'late_approved',
        'late_approved_by', 'late_approved_at', 'created_at', 'updated_at',
    ]
    
    fieldsets = (
        ('Employee', {
            'fields': ['employee']
        }),
        ('Attendance Details', {
            'fields': ['date', 'check_in', 'check_out', 'status', 'message_late']
        }),
        ('Late Approval', {
            'fields': ['late_approved', 'late_approved_by', 'late_approved_at'],
        }),
        ('Calculated Fields', {
            'fields': ['total_hours', 'overtime_hours', 'is_late'],
            'classes': ['collapse']
        }),
        ('Timestamps', {
            'fields': ['created_at', 'updated_at'],
            'classes': ['collapse']
        }),
    )


@admin.register(PaidLeave)
class PaidLeaveAdmin(admin.ModelAdmin):
    list_display = ['employee', 'leave_type', 'start_time', 'end_time', 'approved']
    list_filter = ['leave_type', 'approved', 'start_time']
    search_fields = ['employee__emp_id', 'employee__name']
    readonly_fields = ['duration_days', 'created_at', 'updated_at']
    
    fieldsets = (
        ('Employee & Leave Type', {
            'fields': ['employee', 'leave_type']
        }),
        ('Leave Duration', {
            'fields': ['start_time', 'end_time', 'duration_days']
        }),
        ('Details', {
            'fields': ['reason']
        }),
        ('Approval', {
            'fields': ['approved', 'approved_by']
        }),
        ('Timestamps', {
            'fields': ['created_at', 'updated_at'],
            'classes': ['collapse']
        }),
    )


@admin.register(Shift)
class ShiftAdmin(admin.ModelAdmin):
    list_display = ['name', 'start_time', 'end_time']
    search_fields = ['name']


@admin.register(EmployeeShiftHistory)
class EmployeeShiftHistoryAdmin(admin.ModelAdmin):
    list_display = ['employee', 'shift', 'from_date', 'to_date', 'salary']
    list_filter = ['shift', 'from_date', 'to_date']
    search_fields = ['employee__name', 'employee__emp_id', 'shift__name']
    readonly_fields = ['salary', 'shift_start_time', 'shift_end_time']
    autocomplete_fields = ['employee', 'shift']


@admin.register(Holiday)
class HolidayAdmin(admin.ModelAdmin):
    list_display = ['date', 'name', 'is_paid']
    list_filter = ['is_paid', 'date']
    search_fields = ['name']


@admin.register(Overtime)
class OvertimeAdmin(admin.ModelAdmin):
    list_display = ['employee', 'date', 'start_time', 'end_time', 'status', 'approved_by']
    list_filter = ['status', 'date']
    search_fields = ['employee__name', 'employee__emp_id']


@admin.register(Salary)
class SalaryAdmin(admin.ModelAdmin):
    list_display = ['employee', 'salary', 'effective_from', 'effective_to', 'created_at']
    list_filter = ['effective_from']
    search_fields = ['employee__name', 'employee__emp_id']
    readonly_fields = ['created_at']
