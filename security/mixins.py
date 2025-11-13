# security/mixins.py

from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.views.generic.list import ListView
from .visibility import filter_visible
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.apps import apps
from django.contrib.auth import get_user_model
from security.current_user import get_current_user  # cf. middleware ci-dessous

User = get_user_model()


class VisibilityMixin:
    """
    - Filtre le queryset d'une ListView/DetailView
    - Injecte request.user dans les kwargs du formulaire
    pour que VisibilityFormMixin sache filtrer les ForeignKeys.
    """

    

    def get_queryset(self):
        qs = super().get_queryset()
        return filter_visible(qs, self.request.user)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        # On passe le request au form pour qu'il sache filtrer ses champs FK
        kwargs["request"] = self.request
        return kwargs
        

class ScopedPermissionRequiredMixin(PermissionRequiredMixin):
    raise_exception = True
    permission_required = None
    def get_queryset(self):
        qs = super().get_queryset()
        return filter_visible(qs, self.request.user)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["request"] = self.request
        return kwargs
    
    def get_permission_required(self):
        """
        Déduit automatiquement la permission à partir du modèle et de l'action.
        Ex: gestion.change_documentdemande
        """

        opts = self.get_model_opts()
        action = self.get_action_name()
        if self.permission_required:
            return super().get_permission_required()
        return (f"{opts.app_label}.{action}_{opts.model_name}",)

    def get_model_opts(self):
        return self.model._meta

    def get_action_name(self):
        # basé sur la vue
        if self.__class__.__name__.lower().endswith("createview"):
            return "add"
        elif self.__class__.__name__.lower().endswith("updateview"):
            return "change"
        elif self.__class__.__name__.lower().endswith("deleteview"):
            return "delete"
        else:
            return "view"
        
    def get_queryset(self):
        return filter_visible(super().get_queryset(), self.request.user)


# class TimeStampedModel(models.Model):
#     date_creation = models.DateTimeField(auto_now_add=True,editable=False)
#     date_modif = models.DateTimeField(auto_now=True,editable=False)
#     created_by = models.ForeignKey(User, related_name="%(class)s_created", null=True, blank=True, on_delete=models.SET_NULL,editable=False)
#     updated_by = models.ForeignKey(User, related_name="%(class)s_updated", null=True, blank=True, on_delete=models.SET_NULL,editable=False)

#     # ⚡️ NOUVEAU : périmètre de visibilité "imprimé" sur la ligne
#     scope_level  = models.CharField(max_length=16, choices=[("national","National"),("regional","Régional"),("local","Local")], null=True, blank=True,editable=False)
#     scope_region = models.ForeignKey("gestion.Region", on_delete=models.SET_NULL, null=True, blank=True, related_name="%(class)s_scope_region",editable=False)
#     scope_eglise = models.ForeignKey("gestion.EgliseLocale", on_delete=models.SET_NULL, null=True, blank=True, related_name="%(class)s_scope_eglise",editable=False)
#     scope_institut = models.ForeignKey("gestion.Institut", on_delete=models.SET_NULL, null=True, blank=True, related_name="%(class)s_scope_institut",editable=False)

#     class Meta:
#         abstract = True

#     # ↪️ Hook : si un modèle veut forcer son périmètre depuis ses propres FK (ex Culte.eglise)
#     def infer_scope_from_instance(self):
#         """
#         Par défaut: ne fait rien. Les modèles concrets peuvent override:
#         - si self a un champ eglise -> fixer scope_level='local' + scope_eglise
#         - si self a un champ region -> fixer scope_level='regional' + scope_region
#         - etc.
#         """
#         return

#     def set_scope_from_user(self, user: User):
#         """
#         Si pas de scope déjà posé par infer_scope_from_instance,
#         déduit depuis le rôle principal de l'utilisateur.
#         """
#         if not user or not user.is_authenticated:
#             return
#         # Choix simple : on prend le premier rôle (ou ton "rôle par défaut")
#         ra = user.role_assignments.order_by(
#             models.Case(
#                 models.When(niveau="local", then=models.Value(0)),
#                 models.When(niveau="regional", then=models.Value(1)),
#                 models.When(niveau="national", then=models.Value(2)),
#                 default=models.Value(3),
#                 output_field=models.IntegerField(),
#             )
#         ).first()
#         if not ra:
#             return
#         # Remplir le périmètre si pas déjà posé
#         if not self.scope_level:
#             self.scope_level = ra.niveau
#         if not self.scope_region and ra.region_id:
#             self.scope_region = ra.region
#         if not self.scope_eglise and ra.eglise_id:
#             self.scope_eglise = ra.eglise
#         if not self.scope_institut and ra.institut_id:
#             self.scope_institut = ra.institut

#     def save(self, *args, **kwargs):
#         user = get_current_user()
#         # created_by / updated_by
#         if not self.pk and not self.created_by and user and user.is_authenticated:
#             self.created_by = user
#         if user and user.is_authenticated:
#             self.updated_by = user

#         # 1) Laisser un modèle concret "forcer" son périmètre (ex: depuis FK eglise/region)
#         self.infer_scope_from_instance()
#         # 2) Sinon, déduire depuis le rôle de l'utilisateur
#         self.set_scope_from_user(user)

#         super().save(*args, **kwargs)


# mixins.py
from django.contrib import messages
from django.shortcuts import redirect
from gestion.utils_scope import user_est_source, user_est_destination


from django.shortcuts import get_object_or_404

from django.core.exceptions import ImproperlyConfigured

class _ResolveObjectMixin:
    def _resolve_object(self, **kwargs):
        # 1) si la vue a get_object(), on l’utilise
        if hasattr(self, "get_object"):
            return super().get_object()  # attention au MRO
        # 2) sinon, on retombe sur model + pk_url_kwarg
        model = getattr(self, "model", None)
        pk_kw = getattr(self, "pk_url_kwarg", "pk")
        if not model:
            raise ImproperlyConfigured("Définis 'model' ou fournis get_object().")
        return get_object_or_404(model, pk=kwargs.get(pk_kw))

class RequireSourceMixin(_ResolveObjectMixin):
    error_message = "Action réservée à l’église source."
    def dispatch(self, request, *args, **kwargs):
        obj = self._resolve_object(**kwargs)
        if not user_est_source(request.user, obj):
            messages.error(request, self.error_message)
            return redirect("mouvement_detail", pk=obj.pk)
        # expose pour la méthode post()
        self.object = obj
        return super().dispatch(request, *args, **kwargs)

class RequireDestinationMixin(_ResolveObjectMixin):
    error_message = "Action réservée à l’église destinataire."
    def dispatch(self, request, *args, **kwargs):
        obj = self._resolve_object(**kwargs)
        if not user_est_destination(request.user, obj):
            messages.error(request, self.error_message)
            return redirect("mouvement_detail", pk=obj.pk)
        self.object = obj
        return super().dispatch(request, *args, **kwargs)


from django.http import Http404
from gestion.utils_scope import resolve_user_scope_level, resolve_user_eglise
from gestion.models import MouvementMembre
class ScopedAccessMixin:
    """
    Restreint TOUTES les vues au périmètre visible de l'utilisateur.
    À utiliser sur ListView, DetailView et toutes les vues SingleObjectMixin.
    """
    def get_queryset(self):
        qs = getattr(super(), "get_queryset", lambda: MouvementMembre.objects.all())()
        return (qs.select_related("membre", "eglise_source", "eglise_destination")
                  .visibles_pour(self.request.user, resolve_user_scope_level, resolve_user_eglise))
