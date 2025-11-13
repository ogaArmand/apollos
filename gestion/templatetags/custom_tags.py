from django import template

register = template.Library()



@register.filter
def get_attr(obj, attr):
    if attr == "Eglise":
        return obj.cible.nom if obj.cible else "-"
    return getattr(obj, attr, "")