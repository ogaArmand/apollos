from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm, PasswordResetForm
from django.contrib.auth.models import User
from .models import RoleAssignment
from django.contrib.auth import get_user_model
from gestion.models import Membre
from .visibility import filter_visible

User = get_user_model()


# class VisibilityFormMixin(forms.BaseForm):
#     """
#     À mettre avant ModelForm dans l’héritage.
#     Filtre automatiquement tous les ModelChoiceField / QuerySet-aware fields
#     avec filter_visible(qs, request.user) si on lui fournit user dans kwargs.
#     """
#     def __init__(self, *args, **kwargs):
#         self.request = kwargs.pop("request", None)
#         user = kwargs.pop("user", None) or getattr(self.request, "user", None)
#         super().__init__(*args, **kwargs)

#         if user and getattr(user, "is_authenticated", False):
#             for name, field in self.fields.items():
#                 qs = getattr(field, "queryset", None)
#                 if qs is not None:
#                     field.queryset = filter_visible(qs, user)

class VisibilityFormMixin(forms.BaseForm):
    def __init__(self, *args, **kwargs):
        request = kwargs.pop("request", None)
        user = kwargs.pop("user", None) or (request.user if request else None)
        super().__init__(*args, **kwargs)

        if user and user.is_authenticated:
            # Admin : pas de filtrage
            if getattr(user, "is_superuser", False):
                return

            from .visibility import filter_visible
            for f in self.fields.values():
                qs = getattr(f, "queryset", None)
                if qs is not None:
                    try:
                        f.queryset = filter_visible(qs, user)
                    except Exception:
                        # on ne casse jamais le rendu du formulaire
                        pass

                    
class CustomAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Nom d'utilisateur"})
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Mot de passe"})
    )


class CustomUserCreationForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({"class": "form-control"})


class CustomPasswordResetForm(PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].widget.attrs.update(
            {"class": "form-control", "placeholder": "Votre email"}
        )


class RoleAssignmentForm(forms.ModelForm):
    class Meta:
        model = RoleAssignment
        fields = ("user", "role", "niveau", "region", "eglise", "institut", "actif", "date_debut", "date_fin")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Optionnel: limiter les queryset des regions/eglises ici si besoin
        for f in self.fields.values():
            f.widget.attrs.update({"class": "form-control"})

    def clean(self):
        cleaned = super().clean()
        # la méthode clean() du modèle valide déjà, ici tu peux ajouter des règles UI si nécessaire
        return cleaned


from security.models import Role, RoleAssignment


class CreateUserFromMembreForm(UserCreationForm):
    membre = forms.ModelChoiceField(
        queryset=Membre.objects.filter(user__isnull=True).order_by("nom"),
        help_text="Choisissez le membre auquel lier ce nouveau compte."
    )
    username = forms.CharField(help_text="Identifiant de connexion")
    email = forms.EmailField(required=False)

    class Meta:
        model = User
        fields = ("membre", "username", "email", "password1", "password2")

    def clean_membre(self):
        m = self.cleaned_data["membre"]
        if m.user_id:
            raise forms.ValidationError("Ce membre a déjà un compte utilisateur.")
        return m
    

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data.get("email") or ""
        if commit:
            user.save()
            membre = self.cleaned_data["membre"]
            membre.user = user
            membre.save(update_fields=["user"])
            role = Role.objects.filter(code="assistante_locale").first()
            if role:
                RoleAssignment.objects.get_or_create(
                    user=user,
                    role=role,
                    niveau="local",
                    eglise=getattr(membre.cible, "id", None) and membre.cible,  # si cible = EgliseLocale
                    actif=True
                )
        return user
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({"class": "form-control"})