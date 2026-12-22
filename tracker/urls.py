from django.contrib.auth import views as auth_views
from django.urls import path
from . import views

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="tracker/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", views.overview, name="overview"),
    path("timesheets/", views.sheet_list, name="sheet_list"),
    path("timesheets/export/", views.my_sheet_export, name="my_sheet_export"),
    path("team-timesheets/", views.team_sheet_list, name="team_sheet_list"),
    path("timesheets/new/", views.sheet_edit, name="sheet_new"),
    path("timesheets/<int:pk>/", views.sheet_detail, name="sheet_detail"),
    path("timesheets/<int:pk>/edit/", views.sheet_edit, name="sheet_edit"),
    path("timesheets/<int:pk>/export/", views.sheet_export, name="sheet_export"),
    path("team/", views.team, name="team"),
    path("team/new/", views.member_edit, name="member_new"),
    path("team/<int:pk>/edit/", views.member_edit, name="member_edit"),
]
