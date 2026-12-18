import random

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from management.models import Notification


class Command(BaseCommand):
    help = 'Generate 200–400 clearly marked sample notifications for one user.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--username',
            required=True,
            help='Username that should receive the generated notifications.',
        )
        parser.add_argument(
            '--count',
            type=int,
            help='Number to generate (200–400). If omitted, a random count is chosen.',
        )
        parser.add_argument(
            '--seed',
            type=int,
            help='Optional random seed for repeatable event and read-status distribution.',
        )

    def handle(self, *args, **options):
        count = options['count']
        if count is None:
            count = random.randint(200, 400)
        if not 200 <= count <= 400:
            raise CommandError('--count must be between 200 and 400.')

        username = options['username']
        try:
            recipient = get_user_model().objects.get(username=username)
        except get_user_model().DoesNotExist:
            raise CommandError(f'No user exists with username "{username}".')

        rng = random.Random(options['seed'])
        event_templates = [
            ('leave_created', 'Sample leave request submitted', 'Sample employee {n} submitted a leave request.'),
            ('leave_approved', 'Sample leave request approved', 'Sample employee {n} had a leave request approved.'),
            ('leave_rejected', 'Sample leave request rejected', 'Sample employee {n} had a leave request rejected.'),
            ('overtime_created', 'Sample overtime submitted', 'Sample employee {n} submitted an overtime request.'),
            ('overtime_approved', 'Sample overtime approved', 'Sample employee {n} had an overtime request approved.'),
            ('overtime_rejected', 'Sample overtime rejected', 'Sample employee {n} had an overtime request rejected.'),
        ]
        now = timezone.now()
        notifications = []
        for index in range(1, count + 1):
            event_type, title, message = rng.choice(event_templates)
            is_read = rng.choice((False, False, False, True))
            notifications.append(Notification(
                recipient=recipient,
                event_type=event_type,
                title=f'[TEST] {title}',
                message=message.format(n=index),
                data={
                    'sample': True,
                    'sample_number': index,
                    'employee_id': f'TEST-{index:04d}',
                    'source': 'generate_notifications command',
                },
                is_read=is_read,
                read_at=now if is_read else None,
            ))

        Notification.objects.bulk_create(notifications, batch_size=200)
        self.stdout.write(self.style.SUCCESS(
            f'Created {count} sample notifications for {recipient.username}. '
            'They are marked with [TEST] and data.sample=true.'
        ))
