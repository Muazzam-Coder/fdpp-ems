from django.core.management.base import BaseCommand
from django.db.models import Q

from management.models import Employee


class Command(BaseCommand):
    help = "Copy employee profile photos to attendance photos; skip missing profile photos."

    def handle(self, *args, **options):
        updated = 0
        queryset = Employee.objects.exclude(Q(profile_img__isnull=True) | Q(profile_img=''))
        for employee in queryset.iterator():
            employee.display_img = employee.profile_img.name
            employee.use_same_photo = True
            employee.show_pic = True
            employee.save(update_fields=['display_img', 'use_same_photo', 'show_pic'])
            updated += 1

        skipped = Employee.objects.filter(
            Q(profile_img__isnull=True) | Q(profile_img='')
        ).count()
        self.stdout.write(self.style.SUCCESS(
            f"Attendance photos synced for {updated} employee(s); "
            f"skipped {skipped} without profile photos."
        ))
