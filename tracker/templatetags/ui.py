from django import template
from django.templatetags.static import static
from django.utils.html import format_html
register = template.Library()

@register.simple_tag
def icon(name):
    return format_html('<svg class="icon" aria-hidden="true"><use href="{}#{}"></use></svg>', static("tracker/icons.svg"), name)

@register.filter
def duration(minutes):
    hours, mins = divmod(int(minutes or 0), 60)
    return f"{hours}h {mins:02d}m" if mins else f"{hours}h"

@register.filter
def initials(user):
    if not user:
        return "?"
    return ((user.first_name[:1] + user.last_name[:1]) or user.username[:2]).upper()

@register.filter
def display_name(user):
    return user.get_full_name() or user.username
