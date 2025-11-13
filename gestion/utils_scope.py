# utils_scope.py
from typing import Optional
from django.contrib.auth import get_user_model
from django.db.models import Q

from gestion.models import EgliseLocale  # adapte l’import à ton projet
# from gestion.models import Region  # si tu veux la région plus tard

User = get_user_model()


def resolve_user_membre(user: User):
    """Retourne le Membre lié à l'utilisateur, sinon None."""
    return getattr(user, "membre", None)


def resolve_user_eglise(user: User) -> Optional[EgliseLocale]:
    """
    Retourne l'église locale portée par le scope du membre connecté.
    Priorité :
      1) m.scope_eglise (rempli par infer_scope_from_instance)
      2) si m.cible est une EgliseLocale → cible
      3) sinon None
    """
    m = resolve_user_membre(user)
    if not m:
        return None

    # 1) scope explicite si présent
    if hasattr(m, "scope_eglise") and getattr(m, "scope_eglise_id", None):
        return m.scope_eglise

    # 2) fallback : cible directe si c’est une église locale
    cible = getattr(m, "cible", None)
    if isinstance(cible, EgliseLocale):
        return cible

    return None


def resolve_user_scope_level(user: User) -> str:
    """
    'local' | 'regional' | 'national' (ou '')
    Dépend du champ m.scope_level que tu remplis déjà dans infer_scope_from_instance().
    """
    m = resolve_user_membre(user)
    return getattr(m, "scope_level", "") if m else ""


def user_can_see_mouvement(user: User, mouvement) -> bool:
    """
    Règle simple : visible si l’utilisateur est dans l’église source OU destination.
    Étend facilement avec niveaux régional/national si besoin.
    """
    level = resolve_user_scope_level(user)
    e_user = resolve_user_eglise(user)

    if level == "national":
        return True

    if level == "regional":
        # Exemple si tu ajoutes un champ Region : voir tous les mouvements dont source/destination est dans sa région
        # return mouvement.eglise_source.region_id == m.scope_region_id or mouvement.eglise_destination.region_id == m.scope_region_id
        pass  # pour l’instant on retombe au test “local” juste après

    if e_user:
        return (mouvement.eglise_source_id == e_user.id) or (mouvement.eglise_destination_id == e_user.id)

    return False


def user_est_source(user: User, mouvement) -> bool:
    e = resolve_user_eglise(user)
    return bool(e and mouvement.eglise_source_id == e.id)


def user_est_destination(user: User, mouvement) -> bool:
    e = resolve_user_eglise(user)
    return bool(e and mouvement.eglise_destination_id == e.id)
