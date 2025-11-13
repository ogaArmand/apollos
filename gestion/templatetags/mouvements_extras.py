from django import template

register = template.Library()

STATUS_TO_CLASS = {
    "VALIDE": "bg-success",
    "EN_ATTENTE_ACCUSE": "bg-warning text-dark",
    "REJETE": "bg-danger",
    "ANNULE": "bg-danger",
    "RECOMMANDATION_EMISE": "bg-secondary",
    "BROUILLON": "bg-secondary",
    "DEMANDE_TRANSFERT": "bg-info text-dark",
    "DEMANDE_VALIDEE": "bg-primary",
    "ACCUSE_RECEPTION": "bg-secondary",
}

TYPE_TO_CLASS = {
    "DEFINITIF": "bg-info",
    "TEMPORAIRE": "bg-secondary",
}

@register.filter
def status_badge_class(statut: str) -> str:
    return STATUS_TO_CLASS.get(statut or "", "bg-secondary")

@register.filter
def type_badge_class(type_value: str) -> str:
    return TYPE_TO_CLASS.get(type_value or "", "bg-secondary")

@register.filter
def or_dash(value):
    """Affiche '—' si valeur vide/None."""
    return value if value not in (None, "", []) else "—"
