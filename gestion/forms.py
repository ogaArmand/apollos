
from django import forms
from .models import *
from django.utils import timezone

from .utils_scope import resolve_user_eglise, resolve_user_scope_level, user_est_source, user_est_destination

# class DynamicModelForm(forms.ModelForm):
#     def __init__(self, *args, **kwargs):
#         super(DynamicModelForm, self).__init__(*args, **kwargs)

#         for field_name in ['created_by', 'updated_by', 'date_creation', 'date_modif']:
#             if field_name in self.fields:
#                 self.fields.pop(field_name)

#         for field_name, field in self.fields.items():
#             if isinstance(field, forms.DateField):
#                 field.widget = forms.DateInput(attrs={
#                     'type': 'date',
#                     'class': 'form-control'
#                 })
#             elif isinstance(field.widget, forms.CheckboxInput):
#                 field.widget.attrs['class'] = 'form-check-input'
#             else:
#                 field.widget.attrs['class'] = 'form-control'

#     class Meta:
#         model = None  # à surcharger dynamiquement
#         fields = "__all__"



# from django.db.models import CharField, TextField
# from django_select2.forms import ModelSelect2Widget, ModelSelect2MultipleWidget

# class DynamicModelForm(forms.ModelForm):
#     def __init__(self, *args, **kwargs):
#         super().__init__(*args, **kwargs)

#         # Retirer certains champs communs
#         for field_name in ['created_by', 'updated_by', 'date_creation', 'date_modif']:
#             self.fields.pop(field_name, None)

#         for field_name, field in self.fields.items():
#             if isinstance(field, forms.ModelChoiceField):
#                 # Récupérer le premier champ texte du modèle
#                 model = field.queryset.model
#                 text_fields = [f.name for f in model._meta.get_fields() 
#                                if isinstance(getattr(model, f.name, None), (CharField, TextField)) 
#                                or getattr(model._meta.get_field(f.name), 'get_internal_type', lambda: None)() in ['CharField','TextField']]

#                 if not text_fields:
#                     text_fields = ['id']  # fallback sur id si pas de champ texte

#                 search_field = f"{text_fields[0]}__icontains"

#                 field.widget = ModelSelect2Widget(
#                     model=model,
#                     search_fields=[search_field],
#                     attrs={'data-placeholder': 'Sélectionnez...', 'class': 'form-control'}
#                 )

#             elif isinstance(field, forms.ModelMultipleChoiceField):
#                 model = field.queryset.model
#                 text_fields = [f.name for f in model._meta.get_fields() if isinstance(getattr(model._meta.get_field(f.name), 'get_internal_type', lambda: None)(), (CharField, TextField))]
#                 if not text_fields:
#                     text_fields = ['id']
#                 search_field = f"{text_fields[0]}__icontains"

#                 field.widget = ModelSelect2MultipleWidget(
#                     model=model,
#                     search_fields=[search_field],
#                     attrs={'data-placeholder': 'Sélectionnez...', 'class': 'form-control'}
#                 )

#             elif isinstance(field, forms.ChoiceField):
#                 field.widget.attrs['class'] = 'form-select select2'

#             elif isinstance(field.widget, forms.CheckboxInput):
#                 field.widget.attrs['class'] = 'form-check-input'

#             elif isinstance(field, forms.DateField):
#                 field.widget = forms.DateInput(attrs={'type': 'date', 'class': 'form-control'})
#             else:
#                 field.widget.attrs['class'] = 'form-control'





class DynamicModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Retirer certains champs communs
        for field_name in ['created_by', 'updated_by', 'date_creation', 'date_modif']:
            self.fields.pop(field_name, None)

        for field_name, field in self.fields.items():
            # Date
            if isinstance(field, forms.DateField):
                field.widget = forms.DateInput(attrs={'type': 'date', 'class': 'form-control'})

            # ForeignKey et ManyToMany
            elif isinstance(field, (forms.ModelChoiceField, forms.ModelMultipleChoiceField)):
                field.widget.attrs['class'] = 'form-control select2'  # ajoute select2 pour JS

            # ChoiceField classique
            elif isinstance(field, forms.ChoiceField):
                field.widget.attrs['class'] = 'form-select select2'

            # # Checkbox
            elif isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs['class'] = 'form-check-input'

            # Tous les autres
            else:
                field.widget.attrs['class'] = 'form-control'



# forms.py
from django import forms
from django.utils import timezone
from .models import MouvementMembre

class MouvementMembreForm(forms.ModelForm):
    class Meta:
        model = MouvementMembre
        fields = ["membre", "type_mouvement", "eglise_source", "eglise_destination", "motif"]

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        e_user = resolve_user_eglise(user) if user else None
        level = resolve_user_scope_level(user) if user else "national"

        # Source : forcée à l’église de l’utilisateur (hors national)
        if level != "national" and e_user:
            self.fields["eglise_source"].queryset = EgliseLocale.objects.filter(pk=e_user.pk)
        # Optionnel : trier
        for f in ("membre", "eglise_source", "eglise_destination"):
            if f in self.fields and hasattr(self.fields[f], "queryset") and self.fields[f].queryset is not None:
                self.fields[f].queryset = self.fields[f].queryset.order_by("nom")



class EmettreRecommandationForm(forms.ModelForm):
    class Meta:
        model = MouvementMembre
        fields = ["numero_lettre", "date_recommandation", "fichier_lettre"]
        labels = {
            "numero_lettre": "Numéro de la lettre",
            "date_recommandation": "Date de la recommandation",
            "fichier_lettre": "Lettre (scan ou PDF)",
        }
        widgets = {
            "numero_lettre": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Ex : LETTRE-2025-001",
            }),
            "date_recommandation": forms.DateInput(attrs={
                "class": "form-control",
                "type": "date",  # HTML5 datepicker
            }),
            "fichier_lettre": forms.ClearableFileInput(attrs={
                "class": "form-control",
            }),
        }

    def clean_date_recommandation(self):
        d = self.cleaned_data.get("date_recommandation")
        return d or timezone.now().date()


class AccuserReceptionForm(forms.Form):
    confirmer = forms.BooleanField(
        required=True,
        label="Je confirme l’accusé de réception de la lettre"
    )


class ChangerStatutForm(forms.Form):
    """Optionnel: pour annuler/rejeter explicitement."""
    motif = forms.CharField(widget=forms.Textarea, required=False)



# forms.py
from django import forms
from .models import EgliseLocale

# mouvements/forms.py
from django import forms
from .models import EgliseLocale
from .utils_scope import resolve_user_eglise
# mouvements/forms.py
from django import forms
from .models import EgliseLocale
from .utils_scope import resolve_user_eglise

class DemanderTransfertForm(forms.Form):
    nouvelle_eglise = forms.ModelChoiceField(
        queryset=EgliseLocale.objects.none(),
        label="Nouvelle église (destinataire souhaitée)",
        widget=forms.Select(attrs={"class": "form-select"})
    )
    motif = forms.CharField(
        label="Motif (optionnel)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 4, "class": "form-control"})
    )

    def __init__(self, *args, user=None, **kwargs):
        """
        Formulaire de demande de transfert :
        - L'église disponible est uniquement celle de l'utilisateur connecté.
        """
        super().__init__(*args, **kwargs)
        self.user = user

        # Récupération de l'église du user
        e_user = resolve_user_eglise(user) if user else None

        if e_user:
            # Limiter le queryset à l’église du user
            self.fields["nouvelle_eglise"].queryset = EgliseLocale.objects.filter(pk=e_user.pk)
            # Pré-sélectionner automatiquement cette église
            self.initial["nouvelle_eglise"] = e_user
        else:
            # Aucun e_user trouvé → champ vide / désactivé
            self.fields["nouvelle_eglise"].queryset = EgliseLocale.objects.none()
            self.fields["nouvelle_eglise"].disabled = True


class ValiderDemandeTransfertForm(forms.Form):
    confirmer = forms.BooleanField(
        required=True,
        initial=True,
        label="Je confirme la validation de la demande de transfert"
    )

class RechercheMouvementForm(forms.Form):
    q = forms.CharField(
        label="Rechercher (numéro de lettre, nom, matricule)",
        widget=forms.TextInput(attrs={"class":"form-control", "placeholder":"LETTRE-2025-001 / Koffi / MAT-1234"})
    )
