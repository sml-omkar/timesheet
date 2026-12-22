from datetime import time
from io import BytesIO
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook
from .models import Profile, Timesheet, Entry
from .forms import EntryFormSet

class WorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        def create(username, role, manager=None):
            user = User.objects.create_user(username, password="ExamplePass123!")
            Profile.objects.create(user=user, role=role, manager=manager, designation="Engineer")
            return user
        cls.admin = create("admin", "admin")
        cls.manager = create("manager", "manager")
        cls.member = create("member", "member", cls.manager)
        cls.other = create("other", "member")
        cls.day = timezone.localdate()
        cls.sheet = Timesheet.objects.create(user=cls.member, date=cls.day, state="submitted")
        Entry.objects.create(timesheet=cls.sheet, start=time(9), end=time(10), activity="Daily review")
        cls.other_sheet = Timesheet.objects.create(user=cls.other, date=cls.day, state="submitted")
        cls.draft = Timesheet.objects.create(user=cls.member, date=cls.day.replace(year=cls.day.year - 1), state="draft")

    def sign_in(self, user):
        self.client.force_login(user)

    def test_visibility_by_role(self):
        self.sign_in(self.manager)
        self.assertEqual(self.client.get(reverse("sheet_detail", args=[self.sheet.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("sheet_detail", args=[self.other_sheet.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("sheet_detail", args=[self.draft.pk])).status_code, 404)
        self.sign_in(self.admin)
        self.assertEqual(self.client.get(reverse("sheet_detail", args=[self.other_sheet.pk])).status_code, 200)
        self.sign_in(self.member)
        self.assertEqual(self.client.get(reverse("sheet_detail", args=[self.other_sheet.pk])).status_code, 404)
        self.assertRedirects(self.client.get(reverse("member_new")), reverse("overview"))

    def test_pages_render(self):
        for user in (self.admin, self.manager, self.member):
            self.sign_in(user)
            for name in ("overview", "sheet_list", "sheet_new"):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.sign_in(self.admin)
        for name in ("team", "member_new"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_admin_creates_user_and_assigns_manager(self):
        self.sign_in(self.admin)
        response = self.client.post(reverse("member_new"), {
            "username": "newuser", "first_name": "New", "last_name": "User",
            "department": "IT", "location": "Office", "designation": "Analyst",
            "role": "member", "manager": self.other.pk,
            "password1": "ExamplePass123!", "password2": "ExamplePass123!",
        })
        self.assertRedirects(response, reverse("team"))
        profile = User.objects.get(username="newuser").profile
        self.assertEqual(profile.manager, self.other)
        self.other.profile.refresh_from_db()
        self.assertEqual(self.other.profile.role, "manager")
        self.assertEqual(profile.designation, "Analyst")

    def test_employee_submits_and_exports(self):
        self.sign_in(self.other)
        day = self.day + timezone.timedelta(days=1)
        response = self.client.post(reverse("sheet_new"), {
            "date": day.isoformat(), "department": "IT", "location": "Office",
            "form-TOTAL_FORMS": "1", "form-INITIAL_FORMS": "0",
            "form-MIN_NUM_FORMS": "1", "form-MAX_NUM_FORMS": "50",
            "form-0-start": "09:00", "form-0-end": "10:30", "form-0-activity": "Review",
            "form-0-ticket": "REQ-12", "form-0-location": "Office", "form-0-status": "Done",
            "action": "submit",
        })
        sheet = Timesheet.objects.get(user=self.other, date=day)
        self.assertRedirects(response, reverse("sheet_detail", args=[sheet.pk]))
        self.assertEqual(sheet.state, "submitted")
        self.assertEqual(sheet.minutes, 90)
        export = self.client.get(reverse("sheet_export", args=[sheet.pk]))
        workbook = load_workbook(BytesIO(export.content))
        self.assertEqual(workbook.active["C8"].value, "Review")

    def test_overlapping_entries_rejected(self):
        form = EntryFormSet({
            "form-TOTAL_FORMS": "2", "form-INITIAL_FORMS": "0",
            "form-0-start": "09:00", "form-0-end": "11:00", "form-0-activity": "A", "form-0-status": "Done",
            "form-1-start": "10:00", "form-1-end": "12:00", "form-1-activity": "B", "form-1-status": "Done",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("overlap", str(form.non_form_errors()))

    def test_edit_user_and_reporting_loop(self):
        self.sign_in(self.admin)
        response = self.client.post(reverse("member_edit", args=[self.member.pk]), {
            "first_name": "Updated", "last_name": "Member", "is_active": "on",
            "department": "Operations", "location": "Pune", "designation": "Lead Engineer",
            "role": "member", "manager": self.manager.pk,
        })
        self.assertRedirects(response, reverse("team"))
        self.member.profile.refresh_from_db()
        self.assertEqual(self.member.profile.designation, "Lead Engineer")
        response = self.client.post(reverse("member_edit", args=[self.manager.pk]), {
            "first_name": "Manager", "is_active": "on", "role": "manager",
            "manager": self.member.pk,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "reporting loop")

    def test_manager_cannot_edit_report_sheet(self):
        self.sign_in(self.manager)
        self.assertEqual(self.client.get(reverse("sheet_edit", args=[self.sheet.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("sheet_export", args=[self.other_sheet.pk])).status_code, 404)
