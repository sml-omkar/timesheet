from datetime import datetime, timedelta, time
from functools import wraps
from io import BytesIO
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.utils import timezone
from django.utils.dateparse import parse_date
from .forms import SheetForm, EntryFormSet, MemberForm, MemberEditForm
from .models import Profile, Timesheet, Entry
from .context import role_for

def admin_required(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if role_for(request.user) != "admin":
            return redirect("overview")
        return view(request, *args, **kwargs)
    return wrapped

def visible_sheets(user):
    qs = Timesheet.objects.select_related("user").prefetch_related("entries")
    role = role_for(user)
    if role == "admin":
        return qs
    if role == "manager":
        return qs.filter(Q(user=user) | Q(user__profile__manager=user, state=Timesheet.State.SUBMITTED))
    return qs.filter(user=user)

def sheet_for(request, pk):
    return get_object_or_404(visible_sheets(request.user), pk=pk)

@login_required
def overview(request):
    today = timezone.localdate()
    monday = today - timedelta(days=today.weekday())
    sheets = list(visible_sheets(request.user).filter(state=Timesheet.State.SUBMITTED))
    week = [s for s in sheets if monday <= s.date <= today]
    days = []
    for i in range(7):
        day = monday + timedelta(days=i)
        minutes = sum(s.minutes for s in week if s.date == day)
        days.append({"label": day.strftime("%a"), "minutes": minutes, "today": day == today})
    highest = max(d["minutes"] for d in days)
    peak = max(480, ((highest + 239) // 240) * 240)
    for day in days:
        day["height"] = round(day["minutes"] / peak * 100)
    chart_ticks = [peak * step // 4 for step in range(4, -1, -1)]
    recent = list(visible_sheets(request.user)[:6])
    role = role_for(request.user)
    people = User.objects.filter(is_active=True).select_related("profile")
    if role == "manager":
        people = people.filter(profile__manager=request.user)
    members = people.count() if role in ("admin", "manager") else 1
    active = []
    if role in ("admin", "manager"):
        for user in people.order_by("first_name", "username")[:5]:
            last = next((s for s in sheets if s.user_id == user.pk), None)
            active.append({"user": user, "last": last})
    return render(request, "tracker/overview.html", {
        "today": today, "week_start": monday, "week_end": monday + timedelta(days=6),
        "week_minutes": sum(s.minutes for s in week), "week_count": len(week),
        "members": members, "days": days, "chart_ticks": chart_ticks,
        "recent": recent, "active": active,
        "today_sheet": Timesheet.objects.filter(user=request.user, date=today).first(),
        "draft_count": Timesheet.objects.filter(user=request.user, state=Timesheet.State.DRAFT).count(),
    })

@login_required
def sheet_list(request):
    return render(request, "tracker/my_timesheets.html", my_sheet_context(request))

def my_sheet_context(request, editing_pk=None, bound_form=None, bound_entries=None,
                     new_form=None, new_entries=None):
    qs = Timesheet.objects.filter(user=request.user).select_related("user").prefetch_related("entries")
    start = request.GET.get("start", "")
    end = request.GET.get("end", "")
    state = request.GET.get("state", "")
    try:
        start_date = parse_date(start) if start else None
        end_date = parse_date(end) if end else None
    except ValueError:
        start_date = end_date = None
    if start_date:
        qs = qs.filter(date__gte=start_date)
    if end_date:
        qs = qs.filter(date__lte=end_date)
    if state in dict(Timesheet.State.choices):
        qs = qs.filter(state=state)
    sheets = list(qs)
    for sheet in sheets:
        editing = sheet.pk == editing_pk
        form = bound_form if editing else SheetForm(instance=sheet)
        entries = list(sheet.entries.all())
        initial = [{key: getattr(entry, key) for key in
                    ("start", "end", "activity", "ticket", "location", "status", "is_break")}
                   for entry in entries] or [{}]
        formset = bound_entries if editing else EntryFormSet(initial=initial)
        form_id = f"inline-sheet-{sheet.pk}"
        empty = formset.empty_form
        for item in [form, *formset.forms, empty]:
            for field in item.fields.values():
                field.widget.attrs["form"] = form_id
                if not editing:
                    field.widget.attrs["disabled"] = True
        sheet.inline_form = form
        sheet.inline_entries = formset
        sheet.inline_empty = empty
        sheet.inline_rows = [(entries[i] if i < len(entries) else None, item)
                             for i, item in enumerate(formset.forms)]
        sheet.inline_count = len(sheet.inline_rows)
        sheet.inline_editing = editing
    today = timezone.localdate()
    show_today = (
        not Timesheet.objects.filter(user=request.user, date=today).exists()
        and (not start_date or start_date <= today)
        and (not end_date or end_date >= today)
        and state != Timesheet.State.SUBMITTED
    )
    if new_form is not None:
        show_today = True
    if show_today and new_form is None:
        profile = getattr(request.user, "profile", None)
        new_form = SheetForm(initial={"date": today,
                                      "department": profile.department if profile else "",
                                      "location": profile.location if profile else ""})
        new_entries = EntryFormSet(initial=[{"status": "Done"}])
    next_midnight = timezone.make_aware(datetime.combine(today + timedelta(days=1), time.min))
    return {"sheets": sheets, "start": start, "end": end, "state": state,
            "today": today, "show_today": show_today, "today_form": new_form,
            "today_entries": new_entries, "next_midnight": next_midnight.isoformat()}

@login_required
def team_sheet_list(request):
    qs = visible_sheets(request.user)
    if role_for(request.user) not in ("admin", "manager"):
        return redirect("sheet_list")
    state = request.GET.get("state", "")
    date = request.GET.get("date", "")
    user_id = request.GET.get("user", "")
    if state in dict(Timesheet.State.choices):
        qs = qs.filter(state=state)
    try:
        parsed = parse_date(date) if date else None
    except ValueError:
        parsed = None
    if parsed:
        qs = qs.filter(date=parsed)
    if role_for(request.user) in ("admin", "manager") and user_id.isdigit():
        qs = qs.filter(user_id=int(user_id))
    return render(request, "tracker/list.html", {
        "sheets": qs, "state": state, "date": date, "user_id": user_id,
        "members": (User.objects.all() if role_for(request.user) == "admin" else
                    User.objects.filter(Q(pk=request.user.pk) | Q(profile__manager=request.user))
                    if role_for(request.user) == "manager" else User.objects.none()).order_by("first_name", "username"),
    })

@login_required
def sheet_detail(request, pk):
    return render(request, "tracker/detail.html", {"sheet": sheet_for(request, pk)})

@login_required
def sheet_edit(request, pk=None):
    sheet = get_object_or_404(Timesheet, pk=pk, user=request.user) if pk else Timesheet(user=request.user)
    if request.method == "POST":
        form = SheetForm(request.POST, instance=sheet)
        entries = EntryFormSet(request.POST)
        valid_sheet = form.is_valid()
        valid_entries = entries.is_valid()
        if valid_sheet:
            duplicate = Timesheet.objects.filter(user=request.user, date=form.cleaned_data["date"]).exclude(pk=sheet.pk)
            if duplicate.exists():
                form.add_error("date", "You already have a timesheet for this date.")
                valid_sheet = False
        if valid_sheet and valid_entries:
            with transaction.atomic():
                sheet = form.save(commit=False)
                sheet.user = request.user
                sheet.state = Timesheet.State.SUBMITTED if request.POST.get("action") == "submit" else Timesheet.State.DRAFT
                sheet.submitted_at = timezone.now() if sheet.state == Timesheet.State.SUBMITTED else None
                sheet.save()
                sheet.entries.all().delete()
                for i, entry_form in enumerate(entries.forms):
                    data = entry_form.cleaned_data
                    if data and not data.get("DELETE") and data.get("start"):
                        Entry.objects.create(timesheet=sheet, position=i, **{
                            k: data[k] for k in ["start", "end", "activity", "ticket", "location", "status", "is_break"]
                        })
            messages.success(request, "Timesheet submitted." if sheet.state == Timesheet.State.SUBMITTED else "Draft saved.")
            if request.POST.get("inline") == "1":
                query = request.GET.urlencode()
                return redirect(reverse("sheet_list") + ("?" + query if query else "") + f"#sheet-{sheet.pk}")
            return redirect("sheet_detail", pk=sheet.pk)
        if not pk and request.POST.get("inline") == "1":
            return render(request, "tracker/my_timesheets.html",
                          my_sheet_context(request, new_form=form, new_entries=entries))
        if pk and request.POST.get("inline") == "1":
            return render(request, "tracker/my_timesheets.html",
                          my_sheet_context(request, pk, form, entries))
    else:
        profile, _ = Profile.objects.get_or_create(user=request.user)
        form = SheetForm(instance=sheet, initial={} if pk else {
            "date": timezone.localdate(), "department": profile.department, "location": profile.location})
        initial = list(sheet.entries.values("start", "end", "activity", "ticket", "location", "status", "is_break")) if pk else []
        entries = EntryFormSet(initial=initial or [{"status": "Done"}])
    return render(request, "tracker/edit.html", {"form": form, "entries": entries, "sheet": sheet if pk else None})

@login_required
def team(request):
    role = role_for(request.user)
    if role not in ("admin", "manager"):
        return redirect("overview")
    members = User.objects.select_related("profile", "profile__manager")
    if role == "manager":
        members = members.filter(profile__manager=request.user)
    return render(request, "tracker/team.html", {"members": members.order_by("first_name", "username")})

@admin_required
def member_edit(request, pk=None):
    member = get_object_or_404(User, pk=pk) if pk else None
    form_class = MemberEditForm if member else MemberForm
    form = form_class(request.POST or None, instance=member)
    if request.method == "POST" and form.is_valid():
        if member and (member.pk == request.user.pk or member.is_superuser) and (not form.cleaned_data["is_active"] or form.cleaned_data["role"] != "admin"):
            form.add_error(None, "Administrator access must be retained for this account.")
        else:
            form.save()
            messages.success(request, "Team member updated." if member else "Team member created.")
            return redirect("team")
    return render(request, "tracker/member_edit.html", {"form": form, "member": member})

@login_required
@require_POST
def my_sheet_export(request):
    dates = set()
    for value in request.POST.getlist("dates"):
        try:
            day = parse_date(value)
        except ValueError:
            day = None
        if day:
            dates.add(day)
    sheets = list(Timesheet.objects.filter(user=request.user, date__in=dates).prefetch_related("entries").order_by("date"))
    if not sheets:
        messages.error(request, "Select at least one timesheet day to download.")
        return redirect("sheet_list")

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "My Timesheets"
    ws.append(["Daily IT Engineer Timesheet"])
    ws.merge_cells("A1:I1")
    ws.append(["Employee Name: " + (request.user.get_full_name() or request.user.username)])
    ws.merge_cells("A2:I2")
    ws.append([])
    ws.append(["Date", "Time", "Task / Activity", "Ticket / Request ID", "Location / User",
               "Status", "Department", "Work location", "Timesheet state"])
    for sheet in sheets:
        for entry in sheet.entries.all():
            ws.append([sheet.date, f"{entry.start:%H:%M} - {entry.end:%H:%M}" + (" (Break)" if entry.is_break else ""),
                       entry.activity, entry.ticket or "N/A", entry.location or "N/A", entry.status,
                       sheet.department, sheet.location, sheet.get_state_display()])
    for row in ws.iter_rows():
        for cell in row:
            if cell.data_type == "f":
                cell.data_type = "s"
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for cell in ws[1] + ws[4]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="D9233B")
    for row in ws.iter_rows(min_row=5):
        row[0].number_format = "dd mmm yyyy"
    for i, width in enumerate([18, 25, 65, 24, 24, 18, 24, 24, 20], 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "C5"
    ws.auto_filter.ref = f"A4:I{ws.max_row}"
    stream = BytesIO()
    wb.save(stream)
    response = HttpResponse(stream.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="my-timesheets.xlsx"'
    return response

@login_required
def sheet_export(request, pk):
    sheet = sheet_for(request, pk)
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "Daily Timesheet"
    ws.append(["Daily IT Engineer Timesheet"])
    ws.merge_cells("A1:F1")
    ws.append([])
    ws.append(["Employee Name: " + (sheet.user.get_full_name() or sheet.user.username), "Date: " + str(sheet.date)])
    ws.append(["Department: " + sheet.department, "Location: " + sheet.location])
    ws.append([])
    ws.append([])
    ws.append(["Date", "Time", "Task / Activity", "Ticket / Request ID", "Location / User", "Status"])
    for i, entry in enumerate(sheet.entries.all()):
        ws.append([sheet.date if i == 0 else "", f"{entry.start:%H:%M} - {entry.end:%H:%M}" + (" (Break)" if entry.is_break else ""),
                   entry.activity, entry.ticket or "N/A", entry.location or "N/A", entry.status])
    for cell in ws[1] + ws[7]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="D9233B")
    for i, width in enumerate([25, 26, 75, 25, 25, 18], 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for row in ws.iter_rows(min_row=8):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            # Keep user-entered text as text in the exported workbook.
            if cell.data_type == "f":
                cell.data_type = "s"
    ws.freeze_panes = "C8"
    stream = BytesIO()
    wb.save(stream)
    response = HttpResponse(stream.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="timesheet-{sheet.date}-{sheet.pk}.xlsx"'
    return response
