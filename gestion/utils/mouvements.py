# gestion/utils/mouvements.py
from django.db.models import Q

def eglises_visibles(user, *, EgliseLocale):
    """Retourne un QuerySet d'églises visibles pour l'utilisateur."""
    from security.visibility import filter_visible
    return filter_visible(EgliseLocale.objects.all(), user)

def mouvements_par_role(user, *, MouvementMembre, EgliseLocale):
    """
    Retourne 2 QuerySets restreints aux églises visibles par l'utilisateur:
      - src_qs : mouvements où l'utilisateur est côté ÉMETTEUR (eglise_source)
      - dest_qs: mouvements où l'utilisateur est côté DESTINATAIRE (eglise_destination)
    """
    eglises = eglises_visibles(user, EgliseLocale=EgliseLocale)
    base = MouvementMembre.objects.select_related(
        "membre", "eglise_source", "eglise_destination"
    )
    src_qs  = base.filter(eglise_source__in=eglises)
    dest_qs = base.filter(eglise_destination__in=eglises)
    return src_qs, dest_qs
