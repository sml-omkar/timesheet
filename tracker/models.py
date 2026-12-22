from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator

class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        MANAGER = "manager", "Manager"
        MEMBER = "member", "Team member"

    role = models.CharField(max_length=12, choices=Role.choices, default=Role.MEMBER)
    designation = models.CharField(max_length=100, blank=True)
    manager = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="direct_reports")
    department = models.CharField(max_length=100, blank=True)
    location = models.CharField(max_length=100, blank=True)

    @property
    def display_name(self):
        return self.user.get_full_name() or self.user.username

class Timesheet(models.Model):
    class State(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="timesheets")
    date = models.DateField()
    department = models.CharField(max_length=100, blank=True)
    location = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=12, choices=State.choices, default=State.DRAFT)
    updated_at = models.DateTimeField(auto_now=True)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-date", "-updated_at"]
        constraints = [models.UniqueConstraint(fields=["user", "date"], name="one_sheet_per_day")]

    @property
    def minutes(self):
        return sum(entry.minutes for entry in self.entries.all() if not entry.is_break)

class Entry(models.Model):
    timesheet = models.ForeignKey(Timesheet, on_delete=models.CASCADE, related_name="entries")
    position = models.PositiveIntegerField(default=0)
    start = models.TimeField()
    end = models.TimeField()
    activity = models.CharField(max_length=500)
    ticket = models.CharField(max_length=100, blank=True)
    location = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, choices=[
        ("Done", "Done"), ("In progress", "In progress"), ("Pending", "Pending"),
        ("N/A", "N/A"),
    ], default="Done")
    is_break = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "id"]

    @property
    def minutes(self):
        start = self.start.hour * 60 + self.start.minute
        end = self.end.hour * 60 + self.end.minute
        return max(0, end - start)
