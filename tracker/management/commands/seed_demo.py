from datetime import timedelta, time
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from tracker.models import Profile, Timesheet, Entry

class Command(BaseCommand):
    help = "Create optional local demo accounts and timesheets."

    def add_arguments(self, parser):
        parser.add_argument("--password", required=True, help="Password for newly created demo accounts")

    @transaction.atomic
    def handle(self, *args, **options):
        password = options["password"]
        if len(password) < 8:
            raise CommandError("Use a demo password of at least eight characters.")
        definitions = [
            ("demo_admin", "Asha", "Mehta", "Administrator", "admin", None),
            ("demo_manager", "Arjun", "Rao", "Cloud Lead", "manager", None),
            ("demo_priya", "Priya", "Shah", "Cloud Engineer", "member", "demo_manager"),
            ("demo_rahul", "Rahul", "Patil", "IT Engineer", "member", "demo_manager"),
            ("demo_neha", "Neha", "Desai", "Systems Engineer", "member", "demo_manager"),
            ("demo_vikram", "Vikram", "Jain", "Cloud Engineer", "member", "demo_manager"),
        ]
        users = {}
        for username, first, last, designation, role, manager in definitions:
            user, created = User.objects.get_or_create(username=username, defaults={
                "first_name": first, "last_name": last, "is_staff": role == "admin"})
            if created:
                user.set_password(password)
                user.save()
                Profile.objects.create(user=user, designation=designation, role=role,
                                       department="Cloud Operations", location="Head Office",
                                       manager=users.get(manager))
            users[username] = user
        today = timezone.localdate()
        activities = [
            "Reviewed infrastructure health and daily monitoring reports.",
            "Updated the operational checklist and reviewed service requests.",
            "Coordinated with the team on planned maintenance.",
            "Reviewed resource usage and documented follow-up actions.",
        ]
        for day_offset in range(5):
            day = today - timedelta(days=day_offset)
            if day.weekday() >= 5:
                continue
            for j, username in enumerate(["demo_priya", "demo_rahul", "demo_neha", "demo_vikram"]):
                if day_offset == 0 and j == 3:
                    continue
                sheet, created = Timesheet.objects.get_or_create(user=users[username], date=day, defaults={
                    "department": "Cloud Operations", "location": "Head Office",
                    "state": "submitted", "submitted_at": timezone.now()})
                if created:
                    Entry.objects.bulk_create([
                        Entry(timesheet=sheet, position=0, start=time(9), end=time(12),
                              activity=activities[j], status="Done"),
                        Entry(timesheet=sheet, position=1, start=time(12), end=time(13),
                              activity="Lunch", status="N/A", is_break=True),
                        Entry(timesheet=sheet, position=2, start=time(13), end=time(17),
                              activity=activities[(j + 1) % 4], status="Done"),
                    ])
        self.stdout.write(self.style.SUCCESS("Demo data ready. Sign in with demo_admin, demo_manager or demo_priya."))
