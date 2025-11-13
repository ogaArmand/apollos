# security/templatetags/security_tags.py
from django import template
register = template.Library()

@register.simple_tag
def has_perm(user, perm):
    return user.has_perm(perm)

@register.filter
def has_role(user, role_code):
    return user.is_authenticated and user.role_assignments.filter(role__code=role_code, actif=True).exists()
