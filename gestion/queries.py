# finance/queries.py
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from .models import Dime, Membre, EgliseLocale  # adapte les imports à ton app
from gestion.utils.dates import previous_month_bounds

def qs_pasteurs_base(eglise: EgliseLocale | None = None):
    """
    Point d'entrée unique pour 'l'univers' des pasteurs.
    Ici j'assume que Membre.status.libelle == 'Pasteur'.
    Adapte si tu as un champ/flag différent.
    """
    qs = (Membre.objects
          .select_related("status", "scope_eglise", "scope_region"))
    qs = qs.filter(status__libelle__iexact="pasteur")
    if eglise:
        # logique d’appartenance à une église : via cible=EgliseLocale OU scope imprimé
        qs = qs.filter(
            Q(cible_id=eglise.id, cible_ct__model="egliselocale") |
            Q(scope_eglise=eglise)
        )
    return qs

def split_pasteurs_dime_last_month(eglise: EgliseLocale | None = None, ref_date=None):
    start, end_excl = previous_month_bounds(ref_date or timezone.now().date())

    # Sous-requête: y a-t-il une dîme pour ce pasteur dans l’intervalle ?
    dime_exists = Dime.objects.filter(
        pasteur_id=OuterRef("pk"),
        date__gte=start,
        date__lt=end_excl
    )
    if eglise:
        dime_exists = dime_exists.filter(eglise=eglise)

    base = qs_pasteurs_base(eglise).annotate(a_paye=Exists(dime_exists))

    pasteurs_ayant_paye   = base.filter(a_paye=True)
    pasteurs_nayant_pas   = base.filter(a_paye=False)

    return pasteurs_ayant_paye, pasteurs_nayant_pas, (start, end_excl)




# finance/queries.py (suite)
from .models import Paiement_assure, Assure, Assurance

def qs_assures_base(assurance: Assurance | None = None, eglise: EgliseLocale | None = None):
    """
    Univers des assurés (liés à un Membre). On restreint éventuellement par assurance
    et/ou par église (via appartenance du membre).
    """
    qs = (Assure.objects
          .select_related("membre", "assurance", "membre__status", "membre__scope_eglise"))

    if assurance:
        qs = qs.filter(assurance=assurance)

    if eglise:
        qs = qs.filter(
            Q(membre__cible_id=eglise.id, membre__cible_ct__model="egliselocale") |
            Q(membre__scope_eglise=eglise)
        )

    return qs

def split_assures_paiement_last_month(assurance: Assurance | None = None,
                                      eglise: EgliseLocale | None = None,
                                      ref_date=None):
    start, end_excl = previous_month_bounds(ref_date or timezone.now().date())

    paiement_exists = Paiement_assure.objects.filter(
        assure_id=OuterRef("pk"),
        date_de_paiement__gte=start,
        date_de_paiement__lt=end_excl
    )
    # si tu veux forcer même assurance (sécurité) :
    if assurance:
        paiement_exists = paiement_exists.filter(assurance=assurance)

    base = qs_assures_base(assurance, eglise).annotate(a_paye=Exists(paiement_exists))

    assures_ayant_paye = base.filter(a_paye=True)
    assures_nayant_pas = base.filter(a_paye=False)

    return assures_ayant_paye, assures_nayant_pas, (start, end_excl)
