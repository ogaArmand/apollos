# core/templatetags/textutils.py
from django import template
register = template.Library()

@register.filter
def initials(value: str) -> str:
    if not value:
        return ""
    parts = str(value).strip().split()
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][:1] + parts[-1][:1]).upper()
