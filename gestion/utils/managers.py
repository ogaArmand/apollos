# mouvements/managers.py
from django.db import models
from django.db.models import Q

class MouvementQuerySet(models.QuerySet):
    def visibles_pour(self, user, resolve_user_scope_level, resolve_user_eglise):
        level = resolve_user_scope_level(user)
        e_user = resolve_user_eglise(user)
        if level == "national":
            return self
        if e_user:
            return self.filter(Q(eglise_source=e_user) | Q(eglise_destination=e_user))
        return self.none()

    def a_accuser_pour(self, eglise_dest):
        return self.filter(
            eglise_destination=eglise_dest,
            statut__in=["EN_ATTENTE_ACCUSE","RECOMMANDATION_EMISE","DEMANDE_VALIDEE"]
        )

    def sortants_en_attente(self, eglise_src):
        return self.filter(
            eglise_source=eglise_src,
            statut__in=["BROUILLON","RECOMMANDATION_EMISE","EN_ATTENTE_ACCUSE","DEMANDE_TRANSFERT"]
        )

    def rechercher(self, terme):
        return self.filter(
            Q(numero_lettre__iexact=terme) |
            Q(membre__nom__icontains=terme) |
            Q(membre__matricule__iexact=terme)  # OK si champ existe sinon ignorer côté DB
        )

class MouvementManager(models.Manager.from_queryset(MouvementQuerySet)):
    pass
