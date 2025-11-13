# security/visibility.py
from django.db.models import Q
# utils/visibility.py
from django.db.models import Q
from django.contrib.contenttypes.models import ContentType
from gestion.models import Membre, EgliseLocale, EgliseMissionnaire


def _no_scope_q():
    return (
        Q(scope_level__isnull=True) &
        Q(scope_region__isnull=True) &
        Q(scope_eglise__isnull=True) &
        Q(scope_institut__isnull=True)
    )
# utils_visibility.py
from django.contrib.contenttypes.models import ContentType
from django.db.models import Q
from django.core.exceptions import FieldError


def has_field(model, name: str) -> bool:
    return any(f.name == name for f in model._meta.get_fields())

def _related_field_pointing_to(model_from, model_to_class):
    """
    Cherche un champ FK dans model_from qui pointe vers model_to_class.
    Retourne le nom du champ si trouvé, sinon None.
    """
    for f in model_from._meta.get_fields():
        remote = getattr(f, 'remote_field', None)
        if remote and remote.model == model_to_class:
            return f.name
    return None

def filter_visible(qs, user):
    """
    Filtrage strict selon ton cahier des charges :
      - local  -> filtre uniquement sur champs d'église
      - regional -> filtre uniquement sur champs de région
      - national -> pas de filtre
    Si aucun filtre applicable (ou types incompatibles), retourne qs.none()
    pour be strict (aucune visibilité).
    """
    try:
        membre_user = getattr(user, "membre", None)
        if not (user and user.is_authenticated and membre_user):
            return qs  # pas de scope : pas de filtre appliqué

        scope_level  = getattr(membre_user, "scope_level", None)
        scope_eglise = getattr(membre_user, "scope_eglise", None)
        scope_region = getattr(membre_user, "scope_region", None)

        Model = qs.model

        # --- Cas 1 : modèle Membre avec GenericFK (conserve l'ancienne logique)
        if Model.__name__ == "Membre" and has_field(Model, "content_type") and has_field(Model, "object_id"):
            if scope_level == "national":
                return qs
            if scope_level == "local" and scope_eglise:
                ct = ContentType.objects.get_for_model(scope_eglise.__class__)
                return qs.filter(content_type=ct, object_id=scope_eglise.pk)
            if scope_level == "regional" and scope_region:
                if has_field(Model, "scope_region"):
                    return qs.filter(scope_region=scope_region)
                return qs
            return qs

        # --- Si national : pas de filtre
        if scope_level == "national":
            return qs

        # --- Si local : filtrer STRICTEMENT par église
        if scope_level == "local":
            if not scope_eglise:
                return qs.none()

            for field_name in ("eglise", "eglise_locale", "scope_eglise"):
       
                
                if not has_field(Model, field_name):
                    continue
               
                field_obj = Model._meta.get_field(field_name)
               
                expected_model = getattr(field_obj.remote_field, "model", None)
                
                # Si champ n'est pas relation (rare) -> tenter filtrage direct
                if expected_model is None:
                    try:
                        return qs.filter(**{field_name: scope_eglise})
                    except Exception:
                        continue

                # Si types concordent -> filtrage simple
                
                if isinstance(scope_eglise, expected_model):
                
                    return qs.filter(**{field_name: scope_eglise})

                # Sinon chercher un FK intermédiaire (ex: Model.field -> Membre, et Membre.eglise -> EgliseLocale)
                intermediate = _related_field_pointing_to(expected_model, scope_eglise.__class__)
                if intermediate:
                    return qs.filter(**{f"{field_name}__{intermediate}": scope_eglise})

                # champ présent mais incompatible -> essayer prochain champ
                continue

            # aucun champ compatible trouvé -> pas de visibilité en local
            return qs.none()

        # --- Si regional : filtrer STRICTEMENT par région
        if scope_level == "regional":
            if not scope_region:
                return qs.none()

            for field_name in ("region", "scope_region"):
                if not has_field(Model, field_name):
                    continue

                field_obj = Model._meta.get_field(field_name)
                expected_model = getattr(field_obj.remote_field, "model", None)

                if expected_model is None:
                    try:
                        return qs.filter(**{field_name: scope_region})
                    except Exception:
                        continue

                if isinstance(scope_region, expected_model):
                    return qs.filter(**{field_name: scope_region})

                intermediate = _related_field_pointing_to(expected_model, scope_region.__class__)
                if intermediate:
                    return qs.filter(**{f"{field_name}__{intermediate}": scope_region})

                continue

            # aucun champ compatible trouvé -> pas de visibilité en régional
            return qs.none()

        # Par défaut (si scope_level inconnu) : ne pas filtrer
        return qs

    except FieldError:
        # En cas d'erreur DB liée aux champs, on refuse le filtrage (sécurité)
        return qs.none()



def membres_visibles(user, base_qs=None):
    """
    Retourne un QuerySet de Membre filtré selon les rôles de `user`.
    Règles:
      - niveau local  : uniquement les membres dont la cible est l’ÉgliseLocale du rôle
      - niveau régional: toutes les ÉglisesLocales de la région
      - niveau national: tout
    """
    if base_qs is None:
        base_qs = Membre.objects.all()

    # Si pas de rôle, on ne voit rien (tu peux choisir de retourner base_qs.none() ou tout)
    ra_qs = getattr(user, "role_assignments", None)
    if ra_qs is None:
        return base_qs.none()

    ct_eglise_locale = ContentType.objects.get_for_model(EgliseLocale)
    ct_eglise_missionnaire = ContentType.objects.get_for_model(EgliseMissionnaire)  # si besoin

    filtres = Q()
    a_acces_national = False

    # On parcourt les rôles et on construit un OR logique
    for ra in ra_qs.select_related("region", "eglise"):
        niveau = getattr(ra, "niveau", None)

        # --- Accès NATIONAL: on ne filtre pas
        if niveau == "national":
            a_acces_national = True
            break

        # --- Accès REGIONAL: toutes les églises locales de la région
        if niveau == "regional" and getattr(ra, "region_id", None):
            eglise_ids = (EgliseLocale.objects
                          .filter(region_id=ra.region_id)
                          .values_list("id", flat=True))
            filtres |= Q(content_type=ct_eglise_locale, object_id__in=eglise_ids)

        # --- Accès LOCAL: uniquement l’église du rôle
        if niveau == "local" and getattr(ra, "eglise_id", None):
            filtres |= Q(content_type=ct_eglise_locale, object_id=ra.eglise_id)

        # --- Si tu gères aussi des membres rattachés à EgliseMissionnaire :
        if getattr(ra, "eglise_missionnaire_id", None):
            filtres |= Q(content_type=ct_eglise_missionnaire, object_id=ra.eglise_missionnaire_id)

    if a_acces_national:
        return base_qs.distinct()

    # Pas de rôle donnant un périmètre -> rien
    if not filtres:
        return base_qs.none()

    return base_qs.filter(filtres).distinct()

















# # security/visibility.py
# from django.db.models import Q

# def visibility_q_for_user(user):
#     if not getattr(user, "is_authenticated", False):
#         return Q(pk__in=[])  # rien

#     # accès total pour les superusers (et optionnel: staff)
#     if getattr(user, "is_superuser", False):
#         return Q()  # pas de filtre
#     # if getattr(user, "is_staff", False): return Q()

#     q = Q(scope_level="national")

#     # si pas d'attribut role_assignments, on renvoie déjà ce qui est national
#     role_qs = getattr(user, "role_assignments", None)
#     if role_qs is None:
#         return q

#     for ra in role_qs.select_related("region", "eglise", "institut").all():
#         if ra.niveau == "regional" and ra.region_id:
#             q |= Q(scope_region_id=ra.region_id)
#         if ra.niveau == "local" and ra.eglise_id:
#             q |= Q(scope_eglise_id=ra.eglise_id)
#         if ra.institut_id:
#             q |= Q(scope_institut_id=ra.institut_id)

#     return q

# def filter_visible(qs, user):
#     return qs.filter(visibility_q_for_user(user)).distinct()
