# views/crud_mixins.py
from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy
from django.contrib.messages.views import SuccessMessageMixin

from django.urls import reverse_lazy
from django.core.exceptions import ImproperlyConfigured

# class CRUDMixin:
#     model = None
#     form_class = None
#     template_name = "crud_template.html"
#     success_url = None
#     success_message = "Opération réussie"

#     def get_success_url(self):
#         return self.success_url or reverse_lazy(f"{self.model._meta.model_name}_list")
# core/mixins.py


class CRUDMixin:
    model = None
    form_class = None
    template_name = "crud/template.html"  # à surcharger si nécessaire
    success_url = None
    success_message = "Opération réussie"

    def get_success_url(self):
        if self.success_url:
            return self.success_url
        if self.model:
            try:
                return reverse_lazy(f"{self.model._meta.model_name}_list")
            except Exception as e:
                raise ImproperlyConfigured(
                    f"Impossible de générer success_url automatiquement : {str(e)}"
                )
        raise ImproperlyConfigured(
            "Vous devez définir 'success_url' ou 'model' dans la vue."
        )


# class GenericListView(CRUDMixin, ListView):
#     context_object_name = 'objects'
#     template_name = "crud/list.html"


# class GenericCreateView(SuccessMessageMixin, CRUDMixin, CreateView):
#     template_name = "crud/form.html"
#     success_message = "Ajout effectué avec succès."


# class GenericUpdateView(SuccessMessageMixin, CRUDMixin, UpdateView):
#     template_name = "crud/form.html"
#     success_message = "Mise à jour réussie."


# class GenericDeleteView(SuccessMessageMixin, CRUDMixin, DeleteView):
#     template_name = "crud/confirm_delete.html"
#     context_object_name = 'objects'
#     success_message = "Suppression effectuée."


# core/views.py

class GenericListView(CRUDMixin, ListView):
    template_name = "crud/list.html"

class GenericCreateView(SuccessMessageMixin, CRUDMixin, CreateView):
    template_name = "crud/form.html"
    success_message = "Création effectuée avec succès."

    def form_valid(self, form):
        if hasattr(form.instance, 'created_by') and self.request.user.is_authenticated:
            form.instance.created_by = self.request.user
        return super().form_valid(form)

class GenericUpdateView(SuccessMessageMixin, CRUDMixin, UpdateView):
    template_name = "crud/form.html"
    success_message = "Mise à jour effectuée avec succès."

    def form_valid(self, form):
        if hasattr(form.instance, 'updated_by') and self.request.user.is_authenticated:
            form.instance.updated_by = self.request.user
        return super().form_valid(form)

class GenericDeleteView(SuccessMessageMixin, CRUDMixin, DeleteView):
    template_name = "crud/confirm_delete.html"
    success_message = "Suppression effectuée."

    def delete(self, request, *args, **kwargs):
        messages = getattr(self, 'success_message', None)
        response = super().delete(request, *args, **kwargs)
        if messages:
            self.request.session['messages'] = messages  # si tu veux gérer avec messages framework
        return response
