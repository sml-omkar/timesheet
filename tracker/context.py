def role_for(user):
    if not user.is_authenticated:
        return "member"
    if user.is_superuser:
        return "admin"
    profile = getattr(user, "profile", None)
    return profile.role if profile else "member"

def workspace(request):
    role = role_for(request.user)
    return {"workspace_role": role, "is_workspace_admin": role == "admin",
            "can_view_team": role in ("admin", "manager")}
