from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from django.db.models.signals import pre_save, post_save, post_delete
from django.dispatch import receiver
from django.core.files.storage import FileSystemStorage
from django.core.validators import FileExtensionValidator
from datetime import timedelta, datetime, time
from django.conf import settings
from django.utils.deconstruct import deconstructible
from django.utils.text import slugify
from pathlib import Path
import os


@deconstructible
class EmployeeDocumentStorage(FileSystemStorage):
    """Store employee identity documents in the repository-root documents folder."""
    def __init__(self):
        super().__init__(location=Path(settings.BASE_DIR).parent / 'documents')


def employee_document_upload_path(instance, filename):
    employee = instance.employee
    employee_folder = f"{slugify(employee.name or 'employee')}-{employee.emp_id}"
    safe_filename = os.path.basename(filename)
    return f'{employee_folder}/{safe_filename}'

def get_current_date():
    """Get current date for default field value"""
    return timezone.now().date()

WEEKDAY_CHOICES = [
    (0, 'Monday'),
    (1, 'Tuesday'),
    (2, 'Wednesday'),
    (3, 'Thursday'),
    (4, 'Friday'),
    (5, 'Saturday'),
    (6, 'Sunday'),
]

# User Access Level Model
class UserAccessLevel(models.Model):
    ROLE_CHOICES = [
        ('admin', 'Admin'),
        ('manager', 'Manager'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='access_level')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='manager')
    can_approve_late = models.BooleanField(default=False)
    permission_role = models.ForeignKey(
        'PermissionRole', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='users',
    )
    extra_permissions = models.ManyToManyField(
        'AccessPermission', blank=True, related_name='user_grants',
    )
    denied_permissions = models.ManyToManyField(
        'AccessPermission', blank=True, related_name='user_denials',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'User Access Level'
        verbose_name_plural = 'User Access Levels'

    def __str__(self):
        return f"{self.user.username} - {self.get_role_display()}"


class UiModule(models.Model):
    key = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'name']

    def __str__(self):
        return self.name


class AccessPermission(models.Model):
    slug = models.SlugField(max_length=120, unique=True)
    display_name = models.CharField(max_length=120)
    module = models.ForeignKey(UiModule, on_delete=models.CASCADE, related_name='permissions')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['module__sort_order', 'display_name']

    def __str__(self):
        return self.slug


class PermissionRole(models.Model):
    name = models.CharField(max_length=100, unique=True)
    allowed_modules = models.ManyToManyField(UiModule, blank=True, related_name='roles')
    permissions = models.ManyToManyField(AccessPermission, blank=True, related_name='roles')
    default_module = models.ForeignKey(
        UiModule, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='default_for_roles',
    )
    is_system = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class Notification(models.Model):
    EVENT_CHOICES = [
        ('leave_created', 'Leave Created'),
        ('leave_approved', 'Leave Approved'),
        ('leave_rejected', 'Leave Rejected'),
        ('overtime_created', 'Overtime Created'),
        ('overtime_approved', 'Overtime Approved'),
        ('overtime_rejected', 'Overtime Rejected'),
    ]
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    event_type = models.CharField(max_length=40, choices=EVENT_CHOICES, db_index=True)
    title = models.CharField(max_length=180)
    message = models.TextField()
    data = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['recipient', 'is_read', '-created_at'])]

    def __str__(self):
        return f'{self.event_type} for {self.recipient.username}'

# User Profile Model (for admin/manager profile pictures)
class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    profile_img = models.ImageField(upload_to='profiles/', null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'User Profile'
        verbose_name_plural = 'User Profiles'

    def __str__(self):
        return f"Profile - {self.user.username}"


class Shift(models.Model):
    """Model to manage shift configurations"""
    name = models.CharField(max_length=100, unique=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    description = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.start_time.strftime('%I:%M %p')} - {self.end_time.strftime('%I:%M %p')})"

    def save(self, *args, **kwargs):
        # Detect updates to start/end times so we can propagate changes to
        # EmployeeShiftHistory entries that rely on the Shift defaults.
        is_update = bool(self.pk)
        old_start = old_end = None
        if is_update:
            try:
                old = Shift.objects.get(pk=self.pk)
                old_start, old_end = old.start_time, old.end_time
            except Shift.DoesNotExist:
                old_start = old_end = None

        super().save(*args, **kwargs)

        # If shift times changed, clear stored per-history start/end so those
        # histories fall back to the Shift's current times. Use queryset.update
        # to avoid triggering EmployeeShiftHistory.save auto-population.
        if is_update and (old_start != self.start_time or old_end != self.end_time):
            try:
                # Only clear history times that match the old shift times -
                # this preserves histories which intentionally override times.
                q = EmployeeShiftHistory.objects.filter(shift=self)
                if old_start is not None:
                    q = q.filter(shift_start_time=old_start)
                if old_end is not None:
                    q = q.filter(shift_end_time=old_end)
                q.update(shift_start_time=None, shift_end_time=None)
            except Exception:
                pass


class Employee(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, null=True, blank=True, related_name='employee_profile')

    emp_id = models.IntegerField(unique=True, editable=False, db_index=True)
    name = models.CharField(max_length=255, null=True, blank=True)
    designation = models.CharField(max_length=255, null=True, blank=True)
    profile_img = models.ImageField(upload_to='employees/records/', null=True, blank=False)
    display_img = models.ImageField(upload_to='employees/display/', null=True, blank=True)
    use_same_photo = models.BooleanField(default=False)
    show_pic = models.BooleanField(default=False)
    gender = models.CharField(
        max_length=20,
        choices=[('male', 'Male'), ('female', 'Female'), ('other', 'Other')],
        null=True,
        blank=True,
    )
    dob = models.DateField(null=True, blank=True)
    age = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text='Legacy age value; API age is calculated from dob when available.',
    )
    email = models.EmailField(max_length=254, null=True, blank=True)
    education = models.TextField(null=True, blank=True)

    salary = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, default=None)
    hourly_rate = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, default=None)

    current_shift = models.ForeignKey(
        Shift, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='current_employees'
    )
    weekly_off_day = models.IntegerField(
        null=True, blank=True, choices=WEEKDAY_CHOICES,
        verbose_name="Weekly Off Day"
    )

    address = models.TextField(null=True, blank=True)
    phone = models.CharField(max_length=20, null=True, blank=True)
    CNIC = models.CharField(max_length=20, unique=True, null=True, blank=True)
    relative = models.CharField(max_length=255, null=True, blank=True)
    referance = models.TextField(null=True, blank=True)
    relatives = models.ManyToManyField('self', symmetrical=True, blank=True)
    r_phone = models.CharField(max_length=20, null=True, blank=True)
    r_address = models.TextField(null=True, blank=True)

    status = models.CharField(
        max_length=20,
        choices=[('active', 'Active'), ('inactive', 'Inactive')],
        default='active',
        null=True,
        blank=True,
    )
    deactivated_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='deactivated_employees'
    )
    deactivated_at = models.DateTimeField(null=True, blank=True)
    date_joined = models.DateField(null=True, blank=True, default=None)
    last_modified = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_joined']
        indexes = [
            models.Index(fields=['emp_id']),
            models.Index(fields=['status']),
            models.Index(fields=['date_joined']),
        ]

    def __str__(self):
        return f"{self.name} ({self.emp_id})"

    @property
    def calculated_age(self):
        """Calculate age from date of birth, falling back for legacy records."""
        if not self.dob:
            return self.age
        today = timezone.now().date()
        return today.year - self.dob.year - (
            (today.month, today.day) < (self.dob.month, self.dob.day)
        )

    def save(self, *args, **kwargs):
        if not self.display_img:
            self.show_pic = False
        super().save(*args, **kwargs)

    @property
    def total_hours_today(self):
        today = timezone.now().date()
        today_attendance = self.attendances.filter(date=today)
        return sum(att.total_hours for att in today_attendance)

    def get_shift_for_date(self, target_date):
        """Get the EmployeeShiftHistory entry active on a given date."""
        entries = self._get_shift_history_entries()
        return next((entry for entry in entries if (
            entry.from_date <= target_date and
            (entry.to_date is None or entry.to_date >= target_date)
        )), None)

    def _get_shift_history_entries(self):
        """Reuse prefetched or cached history while evaluating dated shifts."""
        prefetched = getattr(self, '_prefetched_objects_cache', {}).get('shift_history')
        if prefetched is not None:
            return list(prefetched)
        if not hasattr(self, '_shift_history_entries_cache'):
            self._shift_history_entries_cache = list(
                EmployeeShiftHistory.objects.filter(employee=self)
                .select_related('shift').order_by('-from_date')
            )
        return self._shift_history_entries_cache

    def get_active_shift_entry(self):
        """Get the currently active EmployeeShiftHistory entry."""
        return next((entry for entry in self._get_shift_history_entries()
                     if entry.to_date is None), None)

    def get_current_shift(self):
        """Return the shift effective today, preferring dated assignment history."""
        current_entry = self.get_shift_for_date(timezone.now().date())
        if current_entry:
            return current_entry.shift
        # Keep supporting employees created before shift history was introduced.
        if not self._get_shift_history_entries():
            return self.current_shift
        return None


class EmployeeShiftHistory(models.Model):
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name='shift_history'
    )
    shift = models.ForeignKey(
        Shift, on_delete=models.SET_NULL, null=True, related_name='assignment_history'
    )
    from_date = models.DateField()
    to_date = models.DateField(null=True, blank=True)
    salary = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        verbose_name="Salary at time of assignment"
    )
    shift_start_time = models.TimeField(null=True, blank=True)
    shift_end_time = models.TimeField(null=True, blank=True)

    class Meta:
        ordering = ['-from_date']
        indexes = [
            models.Index(fields=['employee', 'from_date']),
            models.Index(fields=['employee', 'to_date']),
        ]

    def __str__(self):
        return f"{self.employee.name} - {self.shift.name} ({self.from_date})"

    def save(self, *args, **kwargs):
        if not self.shift_start_time and self.shift:
            self.shift_start_time = self.shift.start_time
        if not self.shift_end_time and self.shift:
            self.shift_end_time = self.shift.end_time
        if not self.salary and self.employee:
            self.salary = self.employee.salary
        super().save(*args, **kwargs)

    def close(self, on_date):
        """Close this shift assignment on the given date."""
        self.to_date = on_date - timedelta(days=1)
        self.save()


class EmployeeDocument(models.Model):
    DOC_TYPE_CHOICES = [
        ('national_id', 'National ID / CNIC'),
        ('driving_license', 'Driving License'),
        ('passport', 'Passport'),
        ('work_permit', 'Work Permit / Visa'),
        ('org_id', 'Employee / Organization ID'),
        ('security_badge', 'Security / Access Badge'),
        ('clearance_doc', 'Department Clearance'),
        ('other', 'Other Official ID'),
    ]

    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name='documents'
    )
    doc_type = models.CharField(max_length=30, choices=DOC_TYPE_CHOICES)
    custom_type = models.CharField(max_length=120, blank=True, default='')
    doc_number = models.CharField(max_length=120, blank=True, default='')
    expiry_date = models.DateField(null=True, blank=True)
    file = models.FileField(
        storage=EmployeeDocumentStorage(),
        upload_to=employee_document_upload_path,
        validators=[FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp', 'pdf'])],
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at', '-id']

    def __str__(self):
        return f'{self.get_doc_type_display()} for {self.employee.name} ({self.employee.emp_id})'


@receiver(post_delete, sender=EmployeeDocument)
def delete_employee_document_file(sender, instance, **kwargs):
    if instance.file:
        instance.file.delete(save=False)


class Salary(models.Model):
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name='salaries'
    )
    salary = models.DecimalField(max_digits=10, decimal_places=2)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-effective_from']
        indexes = [
            models.Index(fields=['employee', 'effective_from']),
            models.Index(fields=['employee', 'effective_to']),
        ]
        verbose_name_plural = 'Salaries'

    def __str__(self):
        to = self.effective_to or 'Present'
        return f"{self.employee.name} - {self.salary} ({self.effective_from} to {to})"

    def save(self, *args, **kwargs):
        is_new = not self.pk
        if is_new and self.effective_from:
            # Close the previous salary entry
            prev = Salary.objects.filter(
                employee=self.employee, effective_to__isnull=True
            ).exclude(pk=self.pk).first()
            if prev:
                prev.effective_to = self.effective_from - timedelta(days=1)
                prev.save()
        super().save(*args, **kwargs)
        if is_new:
            # Update Employee.salary to match for convenience
            Employee.objects.filter(pk=self.employee_id).update(salary=self.salary)


def get_salary_for_date(employee, target_date):
    """Get the Salary entry active for an employee on a given date.
    Returns the salary Decimal or 0 if none found.
    """
    entry = Salary.objects.filter(
        employee=employee,
        effective_from__lte=target_date,
    ).filter(
        models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=target_date)
    ).order_by('-effective_from').first()
    return entry.salary if entry else (employee.salary or 0)


class Holiday(models.Model):
    date = models.DateField(unique=True)
    name = models.CharField(max_length=200)
    is_paid = models.BooleanField(default=True)

    class Meta:
        ordering = ['date']

    def __str__(self):
        return f"{self.name} ({self.date})"


class Overtime(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ]

    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name='overtimes'
    )
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    approved_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    note = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', '-start_time']

    def __str__(self):
        return f"OT: {self.employee.name} on {self.date}"

    @property
    def total_hours(self):
        start = datetime.combine(self.date, self.start_time)
        end = datetime.combine(self.date, self.end_time)
        if end <= start:
            end += timedelta(days=1)
        duration = (end - start).total_seconds() / 3600
        return round(min(duration, 18.0), 2)


def get_employee_shift_times(employee, target_date=None):
    """Get shift start/end times for an employee, using EmployeeShiftHistory.
    Returns (start_time, end_time) or (None, None) if no shift found.
    """
    target_date = target_date or timezone.now().date()
    entry = employee.get_shift_for_date(target_date)
    if entry:
        shift = entry.shift
        return (
            entry.shift_start_time or (shift.start_time if shift else None),
            entry.shift_end_time or (shift.end_time if shift else None),
        )
    # The FK is a compatibility fallback only for employees with no dated
    # assignments. Falling back to it after a history gap would apply the
    # wrong shift to historical attendance.
    if employee.current_shift and not employee._get_shift_history_entries():
        return (employee.current_shift.start_time, employee.current_shift.end_time)
    return (None, None)


def get_duty_date_for_check_in(employee, check_in_dt, early_threshold_hours=None):
    """Determine the logical duty date for a check-in event.
    
    If an employee arrives in the late evening (e.g., 20:00 - 23:59) for a shift
    that starts at midnight or early morning the next day (e.g., 00:00 - 04:00 AM),
    the attendance record is mapped to tomorrow's date (the shift's duty date).
    """
    if early_threshold_hours is None:
        early_threshold_hours = getattr(settings, 'EARLY_CHECKIN_THRESHOLD_HOURS', 2.0)

    cal_date = check_in_dt.date()
    if check_in_dt.time() >= time(20, 0):
        tomorrow = cal_date + timedelta(days=1)
        s_start, _ = get_employee_shift_times(employee, tomorrow)
        if s_start is not None and s_start <= time(4, 0):
            shift_start_dt = datetime.combine(tomorrow, s_start)
            if hasattr(check_in_dt, 'tzinfo') and check_in_dt.tzinfo is not None and timezone.is_aware(check_in_dt):
                shift_start_dt = timezone.make_aware(shift_start_dt, check_in_dt.tzinfo)
            diff_seconds = (shift_start_dt - check_in_dt).total_seconds()
            if 0 <= diff_seconds <= early_threshold_hours * 3600:
                return tomorrow
    return cal_date


# Grace period for lateness in minutes (configurable via Django settings)
LATE_GRACE_MINUTES = getattr(settings, 'LATE_GRACE_MINUTES', 10)


def get_approved_overtime_for_date(employee, target_date):
    """Returns the first approved Overtime record for an employee on a date, or None."""
    prefetched = getattr(employee, '_prefetched_objects_cache', {}).get('overtimes')
    if prefetched is not None:
        return next((overtime for overtime in prefetched
                     if overtime.date == target_date and overtime.status == 'approved'), None)
    if not hasattr(employee, '_approved_overtime_cache'):
        employee._approved_overtime_cache = {}
    if target_date not in employee._approved_overtime_cache:
        employee._approved_overtime_cache[target_date] = Overtime.objects.filter(
            employee=employee, date=target_date, status='approved'
        ).first()
    return employee._approved_overtime_cache[target_date]


def get_overtime_max_allowed(employee, check_in_dt):
    """Calculate overtime-adjusted max hours for an attendance record.
    
    If approved overtime exists for the attendance date, returns the max of
    18 hours and the hours from check_in to overtime end.
    Otherwise returns 18.0.
    """
    target_date = check_in_dt.date()
    ot = get_approved_overtime_for_date(employee, target_date)
    if ot:
        ot_end = datetime.combine(target_date, ot.end_time)
        if ot.end_time <= ot.start_time:
            ot_end += timedelta(days=1)
        ot_allowed = (ot_end - check_in_dt).total_seconds() / 3600
        return max(18.0, ot_allowed)
    return 18.0


def get_approved_overtime_hours_for_date(employee, target_date):
    """Get total overtime hours for an employee on a date (approved only)."""
    ot = get_approved_overtime_for_date(employee, target_date)
    if ot:
        return float(ot.total_hours)
    return 0.0


class InactiveAttendanceAttempt(models.Model):
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name='inactive_attempts',
        to_field='emp_id'
    )
    attempted_at = models.DateTimeField(auto_now_add=True)
    attempted_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    method = models.CharField(max_length=50, null=True, blank=True)
    message = models.TextField(null=True, blank=True)

    deactivated_by_username = models.CharField(max_length=150, null=True, blank=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-attempted_at']

    def __str__(self):
        return f"InactiveAttempt: {self.employee.emp_id} at {self.attempted_at}"


@receiver(pre_save, sender=Employee)
def auto_generate_emp_id(sender, instance, **kwargs):
    if not instance.emp_id:
        last_employee = Employee.objects.all().order_by('-emp_id').first()
        if last_employee:
            new_id = last_employee.emp_id + 1
        else:
            new_id = 1
        instance.emp_id = new_id


@receiver(post_save, sender=User)
def create_access_level(sender, instance, created, **kwargs):
    if created:
        UserAccessLevel.objects.get_or_create(user=instance)


class Attendance(models.Model):
    STATUS_CHOICES = [
        ('on_time', 'On Time'),
        ('late', 'Late'),
        ('late_approved', 'Late (Approved)'),
        ('absent', 'Absent'),
        ('on_leave', 'On Leave'),
    ]

    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name='attendances',
        to_field='emp_id'
    )
    date = models.DateField(db_index=True)
    check_in = models.DateTimeField()
    check_out = models.DateTimeField(null=True, blank=True)
    message_late = models.TextField(null=True, blank=True, verbose_name="Message (late)")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='on_time')
    late_approved = models.BooleanField(default=False)
    late_approved_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='approved_late_attendances'
    )
    late_approved_at = models.DateTimeField(null=True, blank=True)
    late_approval_reason = models.TextField(null=True, blank=True)
    late_rejected = models.BooleanField(default=False)
    late_rejected_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='rejected_late_attendances'
    )
    late_rejected_at = models.DateTimeField(null=True, blank=True)
    late_rejection_reason = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)

    class Meta:
        ordering = ['-date', '-check_in']
        indexes = [
            models.Index(fields=['employee', 'date']),
            models.Index(fields=['date']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"Attendance: {self.employee.name} - {self.date}"

    @property
    def total_hours(self):
        if self.check_in and self.check_out:
            duration = self.check_out - self.check_in
            hours = duration.total_seconds() / 3600
            max_allowed = get_overtime_max_allowed(self.employee, self.check_in)
            return round(min(hours, max_allowed), 2)
        return 0

    @property
    def overtime_hours(self):
        return get_approved_overtime_hours_for_date(self.employee, self.date)

    @property
    def is_late(self):
        if not self.check_in:
            return False
        s_start, _ = get_employee_shift_times(self.employee, self.date)
        if not s_start:
            return False
        shift_start = datetime.combine(self.date, s_start)
        if hasattr(self.check_in, 'tzinfo') and self.check_in.tzinfo is not None and timezone.is_aware(self.check_in):
            shift_start = timezone.make_aware(shift_start, self.check_in.tzinfo)
        # Respect configured grace period
        return self.check_in > (shift_start + timedelta(minutes=LATE_GRACE_MINUTES))

    @property
    def calculated_status(self):
        """Calculate present status from the saved punch and shift for its date."""
        if self.status not in ('on_time', 'late', 'late_approved') or not self.check_in:
            return self.status
        shift_start, _ = get_employee_shift_times(self.employee, self.date)
        if shift_start is None:
            return self.status
        if not self.is_late:
            return 'on_time'
        return 'late_approved' if self.late_approved else 'late'

    @property
    def calculated_late_message(self):
        """Rebuild the late message from the saved punch and assigned shift."""
        if not self.check_in or self.calculated_status not in ('on_time', 'late', 'late_approved'):
            return self.message_late

        shift_start, _ = get_employee_shift_times(self.employee, self.date)
        if shift_start is None:
            return self.message_late
        if self.calculated_status == 'on_time':
            return 'On time'

        shift_start_dt = datetime.combine(self.date, shift_start)
        if self.check_in.tzinfo is not None and timezone.is_aware(self.check_in):
            shift_start_dt = timezone.make_aware(shift_start_dt, self.check_in.tzinfo)
        total_minutes = max(0, int((self.check_in - shift_start_dt).total_seconds() / 60))
        hours, minutes = divmod(total_minutes, 60)
        if hours and minutes:
            delay = f'{hours}h {minutes}m'
        elif hours:
            delay = f'{hours}h'
        else:
            delay = f'{minutes}m'
        return f'{delay} late (approved)' if self.calculated_status == 'late_approved' else f'{delay} late'


class PaidLeave(models.Model):
    LEAVE_TYPE_CHOICES = [
        ('sick', 'Sick Leave'),
        ('casual', 'Casual Leave'),
        ('earned', 'Earned Leave'),
        ('unpaid', 'Unpaid Leave'),
        ('maternity', 'Maternity Leave'),
    ]

    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name='leaves'
    )
    leave_type = models.CharField(max_length=20, choices=LEAVE_TYPE_CHOICES, default='casual')
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    reason = models.TextField(null=True, blank=True)
    approved = models.BooleanField(default=False)
    approved_by = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-start_time']
        indexes = [
            models.Index(fields=['employee', 'start_time']),
            models.Index(fields=['approved']),
        ]

    def __str__(self):
        return f"Leave: {self.employee.name} ({self.leave_type}) - {self.start_time.date()}"

    @property
    def duration_days(self):
        delta = self.end_time.date() - self.start_time.date()
        return delta.days + 1


class ActivityLog(models.Model):
    CATEGORY_CHOICES = [
        ('auth', 'Authentication'),
        ('employee', 'Employee Management'),
        ('user', 'User Management'),
        ('attendance', 'Attendance'),
        ('leave', 'Leave Management'),
        ('overtime', 'Overtime Management'),
        ('shift', 'Shift Management'),
        ('holiday', 'Holiday Management'),
        ('salary', 'Salary / Payroll'),
        ('other', 'Other'),
    ]

    ACTION_CHOICES = [
        # Auth
        ('login_success', 'Login Success'),
        ('login_failed', 'Login Failed'),
        ('logout', 'Logout'),
        ('password_change', 'Password Changed'),
        ('password_reset', 'Password Reset'),
        ('register_user', 'User Registered'),
        ('create_admin_manager', 'Admin/Manager Created'),

        # Employee
        ('employee_create', 'Employee Created'),
        ('employee_update', 'Employee Updated'),
        ('employee_deactivate', 'Employee Deactivated'),
        ('employee_activate', 'Employee Activated'),
        ('employee_delete', 'Employee Deleted'),

        # User / Access Level
        ('user_create', 'User Created'),
        ('user_update', 'User Updated'),
        ('user_delete', 'User Deleted'),
        ('role_change', 'Role Changed'),

        # Attendance
        ('attendance_checkin', 'Attendance Check-In'),
        ('attendance_checkout', 'Attendance Check-Out'),
        ('attendance_manual_create', 'Manual Attendance Created'),
        ('attendance_update', 'Attendance Updated'),
        ('attendance_delete', 'Attendance Deleted'),
        ('late_approve', 'Late Arrival Approved'),
        ('late_reject', 'Late Arrival Rejected'),

        # Leave
        ('leave_apply', 'Leave Applied'),
        ('leave_approve', 'Leave Approved'),
        ('leave_reject', 'Leave Rejected'),
        ('leave_delete', 'Leave Deleted'),

        # Overtime
        ('overtime_create', 'Overtime Created'),
        ('overtime_approve', 'Overtime Approved'),
        ('overtime_reject', 'Overtime Rejected'),
        ('overtime_delete', 'Overtime Deleted'),

        # Shift
        ('shift_create', 'Shift Created'),
        ('shift_update', 'Shift Updated'),
        ('shift_delete', 'Shift Deleted'),
        ('shift_assign', 'Shift Assigned'),

        # Holiday
        ('holiday_create', 'Holiday Created'),
        ('holiday_update', 'Holiday Updated'),
        ('holiday_delete', 'Holiday Deleted'),

        # Salary
        ('salary_update', 'Salary Updated'),

        ('other', 'Other Activity'),
    ]

    actor = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='activity_logs'
    )
    actor_username = models.CharField(max_length=150, null=True, blank=True)
    actor_name = models.CharField(max_length=255, null=True, blank=True)
    actor_role = models.CharField(max_length=50, null=True, blank=True)

    action_type = models.CharField(max_length=50, choices=ACTION_CHOICES, db_index=True)
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default='other', db_index=True)
    description = models.TextField()

    target_model = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    target_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    target_name = models.CharField(max_length=255, null=True, blank=True)

    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['category', '-created_at']),
            models.Index(fields=['action_type', '-created_at']),
            models.Index(fields=['actor_username', '-created_at']),
            models.Index(fields=['target_model', 'target_id']),
        ]
        verbose_name = 'Activity Log'
        verbose_name_plural = 'Activity Logs'

    def __str__(self):
        return f"[{self.created_at.strftime('%Y-%m-%d %H:%M:%S')}] {self.actor_username or 'System'} - {self.action_type}: {self.description[:50]}"


def get_client_ip(request):
    if not request:
        return None
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip


def log_activity(
    request=None,
    actor=None,
    action_type="other",
    category="other",
    description="",
    target_model=None,
    target_id=None,
    target_name=None,
    details=None,
    async_log=False
):
    """Utility to log activity anywhere across the application."""
    import logging
    try:
        user = actor
        if not user and request and hasattr(request, 'user') and request.user.is_authenticated:
            user = request.user

        actor_username = None
        actor_name = None
        actor_role = None

        if user and hasattr(user, 'username'):
            actor_username = user.username
            actor_name = f"{user.first_name} {user.last_name}".strip() or user.username
            try:
                if hasattr(user, 'access_level'):
                    actor_role = user.access_level.role
                elif user.is_superuser:
                    actor_role = 'admin'
                elif hasattr(user, 'employee_profile'):
                    actor_role = 'employee'
            except Exception:
                pass
        elif request and hasattr(request, 'data') and isinstance(request.data, dict) and request.data.get('username'):
            actor_username = str(request.data.get('username'))

        ip_addr = get_client_ip(request) if request else None
        u_agent = request.META.get('HTTP_USER_AGENT', '') if request else None

        def _do_create():
            try:
                return ActivityLog.objects.create(
                    actor=user if (user and hasattr(user, 'pk') and user.pk) else None,
                    actor_username=actor_username or 'System/Anonymous',
                    actor_name=actor_name or actor_username or 'System/Anonymous',
                    actor_role=actor_role or '',
                    action_type=action_type,
                    category=category,
                    description=description,
                    target_model=str(target_model) if target_model else None,
                    target_id=str(target_id) if target_id is not None else None,
                    target_name=str(target_name) if target_name else None,
                    ip_address=ip_addr,
                    user_agent=u_agent,
                    details=details or {},
                )
            except Exception as ex:
                logging.getLogger('management').error(f"Failed to save activity log: {ex}")
                return None

        from django.db import connection
        if async_log and not getattr(connection, 'in_atomic_block', False):
            import threading
            threading.Thread(target=_do_create, daemon=True).start()
            return None
        else:
            return _do_create()
    except Exception as e:
        logging.getLogger('management').error(f"Failed to log activity: {e}")
        return None

