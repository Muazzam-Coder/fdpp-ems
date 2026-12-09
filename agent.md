# FDPP Project Notes

## Project overview

FDPP is a Django REST Framework backend for employee management, attendance, shifts, leave, overtime, holidays, payroll, and reporting. The `management` Django app contains the main models, API views, serializers, and biometric WebSocket consumer.

## Useful files

- `fdpp_ems/manage.py`: Django management entry point.
- `fdpp_ems/fdpp_ems/settings.py`: project configuration; reads `SERVER_IP` and `SERVER_PORT` from the root `.env`.
- `fdpp_ems/fdpp_ems/urls.py`: project URL routing and JWT token routes.
- `fdpp_ems/management/urls.py`: REST API router.
- `fdpp_ems/management/models.py`: database models and attendance/shift helper logic.
- `fdpp_ems/management/views.py`: API business logic; inspect the relevant view/action before editing.
- `fdpp_ems/management/serializers.py`: API input/output schemas.
- `fdpp_ems/management/consumers.py` and root `biometric_websocket.py`: server and device-side biometric WebSocket handling.
- Shift selection should use `Employee.get_shift_for_date(date)` / `get_employee_shift_times(employee, date)`. `Employee.current_shift` is a compatibility pointer; dated shift history is authoritative whenever history exists. `Attendance.calculated_status` recalculates late/on-time from the saved check-in and the shift effective on `Attendance.date`; API serialization and attendance summaries should use it instead of the stored `status` value.
- `Attendance.calculated_late_message` recalculates the response message from the same saved check-in and assigned shift; attendance list/report responses should use it rather than the stored `message_late` field.
- Attendance response querysets should pass through `attendance_queryset_with_related()` in `management/views.py`. It batches employee, dated shift history, and approved overtime loading; `Employee._get_shift_history_entries()` and `get_approved_overtime_for_date()` reuse those prefetched relations to prevent per-row database queries.
- Project settings have `USE_TZ = False`; use `timezone.now().date()` for the current project date. `timezone.localdate()` raises on the naive datetime returned by this configuration.
- `README.md` and `FRONTEND_API_GUIDE.md`: setup and API documentation.

## Development notes

- The workspace VS Code interpreter is configured to `venv_local_.13/Scripts/python.exe`. The active local environment has Django 5.2.15, Django REST Framework 3.14.0, and django-filter 25.2. The `3.13` environment currently does not contain Django.
- Dependency files differ: root `requirements.txt` pins Django 5.2.15, while `requirements/requirements.txt` pins Django 6.0.3. Both currently pin django-filter 25.2.
- The database is SQLite. The Django settings use Asia/Karachi time and Redis for Channels.
- Preserve existing user changes in the working tree. Before modifying behavior, check `git status` and inspect the relevant code path.
- After every project change, update this file with any new architecture or workflow facts that will help a future coding agent.
