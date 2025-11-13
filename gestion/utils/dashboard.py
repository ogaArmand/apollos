from django.urls import reverse, NoReverseMatch
from typing import Optional, Iterable

# Nommage centralisé des dashboards (clé logique -> nom de route)
DASHBOARD_NAMES = {
    "president": "dashboard_president",
    "regional": "dashboard_regional",
    "local": "dashboard_assistant_local",

    "ordre_et_accueil": "dashboard_protocole_national",
    "ordre_et_accueil": "dashboard_protocole_regional",
    "local": "dashboard_protocole_local",

    "secretaire_national": "dashboard_secretaire_national",
    "responsable_finance": "dashboard_finance",
    # fallback
    "fallback": "dashboard_president",
}


# mapping permission codename (ou "app_label.codename") -> dashboard key
# si un utilisateur a cette permission, on le redirige vers ce dashboard (prioritaire)
PERM_TO_DASH = {
    # exemple:
    "gestion.view_paiement": "responsable_finance",
}

# mapping de role.code -> dashboard key (priorité haute)
ROLE_TO_DASH = {
    # ex: Role.code == "secretaire_national"
    "secretaire_national": "secretaire_national",
    # ajoute d'autres mappings ici
}

def _safe_reverse(name: str) -> str:
    try:
        return reverse(name)
    except NoReverseMatch:
        # fallback
        return reverse(DASHBOARD_NAMES["fallback"])

def _user_roles(user) -> Iterable:
    """
    Retourne les role.code assignés à l'utilisateur.
    Adapte ici si tu stockes les rôles sur user ou sur user.membre.
    """
    # Option A: si tu as User.roles M2M
    if hasattr(user, "roles"):
        return user.roles.values_list("code", flat=True)
    # Option B: si tu stockes les rôles sur user.membre.roles
    membre = getattr(user, "membre", None)
    if membre and hasattr(membre, "roles"):
        return membre.roles.values_list("code", flat=True)
    # Option C: pas de roles configurés → empty
    return []

def _user_has_any_perm(user, perms) -> bool:
    # perms: iterable of "app_label.codename" or codename only (will be checked as "app.codename")
    for p in perms:
        if user.has_perm(p):
            return True
    return False

def get_dashboard_name(user) -> str:
    """
    Détermine la clé du dashboard selon priorité :
    1. superuser
    2. rôles (ROLE_TO_DASH)
    3. permissions (PERM_TO_DASH)
    4. groupes forts (comme PRESIDENt/NATIONAL/REGIONAL/LOCAL)
    5. role_assignments (si tu as un modèle d'assignation)
    6. membre.scope_level
    7. fallback
    """

    # 0) anonymes
    if not getattr(user, "is_authenticated", False):
        return DASHBOARD_NAMES["fallback"]

    # 1) superuser
    if user.is_superuser:
        return DASHBOARD_NAMES["president"]

    # 2) roles (si existants) -> priorité haute
    for code in _user_roles(user):
        dash_key = ROLE_TO_DASH.get(code)
        if dash_key:
            return DASHBOARD_NAMES.get(dash_key, DASHBOARD_NAMES["fallback"])

    # 3) specific permission mapping
    # si l'utilisateur a une permission mappée -> retourne ce dashboard
    for perm, dash_key in PERM_TO_DASH.items():
        if user.has_perm(perm):
            return DASHBOARD_NAMES.get(dash_key, DASHBOARD_NAMES["fallback"])

    # 4) groups fallback (garde ta logique de groupes existante)
    group_names = set(user.groups.values_list("name", flat=True))
    if {"PRESIDENT", "NATIONAL"} & group_names:
        return DASHBOARD_NAMES["president"]
    if "REGIONAL" in group_names:
        return DASHBOARD_NAMES["regional"]
    if {"ASSISTANT_LOCAL", "LOCAL"} & group_names:
        return DASHBOARD_NAMES["local"]

    # 5) role_assignments (si tu as ce champ / relation)
    # exemple si user.role_assignments existe : tu peux adapter ici
    ra = getattr(user, "role_assignments", None)
    if ra:
        ra_best = ra.order_by("niveau").first()  # dépend de ta structure
        if ra_best:
            niveau = getattr(ra_best, "niveau", None)
            if niveau == "local":
                return DASHBOARD_NAMES["local"]
            if niveau == "regional":
                return DASHBOARD_NAMES["regional"]
            if niveau == "national":
                return DASHBOARD_NAMES["president"]

    # 6) scope depuis user.membre (si existant)
    membre = getattr(user, "membre", None)
    if membre:
        scope = getattr(membre, "scope_level", None)
        if scope == "local":
            return DASHBOARD_NAMES["local"]
        if scope == "regional":
            return DASHBOARD_NAMES["regional"]
        if scope == "national":
            return DASHBOARD_NAMES["president"]

    # 7) fallback
    return DASHBOARD_NAMES["fallback"]

def resolve_dashboard_url(user) -> str:
    """
    Retourne le PATH (ex: "/dashboard/president/") en résolvant le nom.
    """
    return _safe_reverse(get_dashboard_name(user))
