from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.forms import formset_factory, BaseFormSet
from .models import Timesheet, Entry, Profile

class SheetForm(forms.ModelForm):
    class Meta:
        model = Timesheet
        fields = ["date", "department", "location"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["aria-label"] = field.label

class EntryForm(forms.ModelForm):
    class Meta:
        model = Entry
        fields = ["start", "end", "activity", "ticket", "location", "status", "is_break"]
        widgets = {
            "start": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "end": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "activity": forms.Textarea(attrs={"rows": 2, "placeholder": "Describe the work completed"}),
            "ticket": forms.TextInput(attrs={"placeholder": "e.g. INC-1042"}),
            "location": forms.TextInput(attrs={"placeholder": "User or location"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["aria-label"] = field.label

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and data["end"] <= data["start"]:
            self.add_error("end", "End time must be after start time on the same day.")
        return data

class BaseEntryFormSet(BaseFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        intervals = []
        for form in self.forms:
            data = getattr(form, "cleaned_data", {})
            if not data or data.get("DELETE") or not data.get("start") or not data.get("end"):
                continue
            intervals.append((data["start"], data["end"]))
        intervals.sort()
        if any(intervals[i][0] < intervals[i - 1][1] for i in range(1, len(intervals))):
            raise forms.ValidationError("Time ranges must not overlap.")

EntryFormSet = formset_factory(EntryForm, formset=BaseEntryFormSet, extra=0,
                              can_delete=True, min_num=1, validate_min=True, max_num=50, validate_max=True)

class ProfileFields(forms.Form):
    department = forms.CharField(max_length=100, required=False)
    location = forms.CharField(max_length=100, required=False)
    designation = forms.CharField(max_length=100, required=False)
    role = forms.ChoiceField(choices=Profile.Role.choices)
    manager = forms.ModelChoiceField(queryset=User.objects.none(), required=False, empty_label="No manager",
                                     help_text="Assigning a team member as manager gives them manager access.")

    def setup_manager(self, user=None):
        qs = User.objects.filter(is_active=True).order_by("first_name", "username")
        if user and user.pk:
            qs = qs.exclude(pk=user.pk)
        self.fields["manager"].queryset = qs

    def clean_manager(self):
        manager = self.cleaned_data.get("manager")
        seen = set()
        current = manager
        while current:
            if current.pk in seen or (getattr(self, "instance", None) and current.pk == self.instance.pk):
                raise forms.ValidationError("This assignment would create a reporting loop.")
            seen.add(current.pk)
            profile = getattr(current, "profile", None)
            current = profile.manager if profile else None
        return manager

    def save_profile(self, user):
        manager = self.cleaned_data.get("manager")
        if manager and not manager.is_superuser:
            profile, _ = Profile.objects.get_or_create(user=manager)
            if profile.role == Profile.Role.MEMBER:
                profile.role = Profile.Role.MANAGER
                profile.save(update_fields=["role"])
        Profile.objects.update_or_create(user=user, defaults={
            field: self.cleaned_data[field] for field in ["department", "location", "designation", "role", "manager"]
        })

class MemberForm(UserCreationForm, ProfileFields):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["username", "first_name", "last_name"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setup_manager()
        self.fields["role"].initial = Profile.Role.MEMBER

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_staff = self.cleaned_data["role"] == Profile.Role.ADMIN
        if commit:
            user.save()
            self.save_profile(user)
        return user

class MemberEditForm(forms.ModelForm, ProfileFields):
    new_password = forms.CharField(required=False, widget=forms.PasswordInput,
                                   help_text="Leave blank to keep the current password.")

    class Meta:
        model = User
        fields = ["first_name", "last_name", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.instance
        self.setup_manager(user)
        if user.pk:
            profile, _ = Profile.objects.get_or_create(user=user)
            for field in ["department", "location", "designation", "role", "manager"]:
                self.fields[field].initial = getattr(profile, field)
            if user.is_superuser:
                self.fields["role"].initial = Profile.Role.ADMIN

    def clean_role(self):
        role = self.cleaned_data["role"]
        if role == Profile.Role.MEMBER and self.instance.pk and self.instance.direct_reports.exists():
            raise forms.ValidationError("Reassign this user’s direct reports before removing manager access.")
        return role

    def clean_new_password(self):
        password = self.cleaned_data.get("new_password")
        if password:
            validate_password(password, self.instance)
        return password

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_staff = self.cleaned_data["role"] == Profile.Role.ADMIN
        if self.cleaned_data.get("new_password"):
            user.set_password(self.cleaned_data["new_password"])
        if commit:
            user.save()
            self.save_profile(user)
        return user
