# security/models.py

from django.db import models
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError

User = get_user_model()

class Role(models.Model):
    """
    Un rôle = un ‘intitulé’ + un paquet de permissions Django
    Ex: 'secretaire_national', 'president_regional', 'assistante_locale'…
    """
    code = models.SlugField(unique=True)               # ex: secretaire_national
    label = models.CharField(max_length=150)           # ex: Secrétaire national
    niveau = models.CharField(                         # niveau “par défaut” du rôle
        max_length=20,
        choices=[('national','National'), ('regional','Régional'), ('local','Local')]
    )
    permissions = models.ManyToManyField(Permission, blank=True)

    def __str__(self):
        return f"{self.label} ({self.niveau})"


class RoleAssignment(models.Model):
    """
    Attribue un rôle à un utilisateur sur un périmètre:
      - national  -> aucun scope requis
      - régional  -> region obligatoire
      - local     -> eglise obligatoire
    Optionnel : institut si tu veux des rôles ciblés Institut.
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="role_assignments")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="assignments")

    niveau = models.CharField(
        max_length=20,
        choices=[('national','National'), ('regional','Régional'), ('local','Local')]
    )
    region = models.ForeignKey('gestion.Region', on_delete=models.CASCADE, null=True, blank=True)
    eglise = models.ForeignKey('gestion.EgliseLocale', on_delete=models.CASCADE, null=True, blank=True)
    institut = models.ForeignKey('gestion.Institut', on_delete=models.CASCADE, null=True, blank=True)

    actif = models.BooleanField(default=True)
    date_debut = models.DateField(null=True, blank=True)
    date_fin = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = "Affectation de rôle"
        verbose_name_plural = "Affectations de rôles"

    def clean(self):
        if self.niveau == 'regional' and not self.region:
            raise ValidationError("La région est obligatoire pour un rôle régional.")
        if self.niveau == 'local' and not self.eglise:
            raise ValidationError("L’église est obligatoire pour un rôle local.")

    def __str__(self):
        scope = "National"
        if self.niveau == 'regional' and self.region:
            scope = f"Région: {self.region}"
        if self.niveau == 'local' and self.eglise:
            scope = f"Église: {self.eglise}"
        return f"{self.user} → {self.role.label} [{scope}]"




# from django.conf import settings
# from django.db import models

# class NiveauHabilitation(models.TextChoices):
#     NATIONAL = "national", "National"
#     REGIONAL = "regional", "Régional"
#     LOCAL   = "local",   "Local"

# class RoleName(models.TextChoices):
#     # Local
#     PASTEUR = "pasteur", "Pasteur"
#     ASSISTANTE_LOCALE = "assistante_locale", "Assistante locale"
#     PROTOCOLE = "protocole", "Protocole"
#     GESTIONNAIRE = "gestionnaire", "Gestionnaire"
#     DEPARTEMENT_LOCAL = "departement_local", "Département (local)"
#     # Régional
#     PRESIDENT_REGIONAL = "president_regional", "Président régional"
#     SECRETAIRE_REGIONAL = "secretaire_regional", "Secrétaire régional"
#     TRESORIER_REGIONAL = "tresorier_regional", "Trésorier régional"
#     # National
#     PRESIDENT_NATIONAL = "president_national", "Président national"
#     SECRETAIRE_NATIONAL = "secretaire_national", "Secrétaire national"
#     TRESORIER_NATIONAL = "tresorier_national", "Trésorier national"
#     ADMINISTRATEUR_GENERAL = "administrateur_general", "Administrateur général"
#     DEPARTEMENT_NATIONAL = "departement_national", "Département (national)"
#     INSTITUT = "institut", "Institut"
#     ASSISTANTE_NATIONALE = "assistante_nationale", "Assistante nationale"

# class RoleAssignment(models.Model):
#     """
#     Un utilisateur peut avoir plusieurs rôles (ex: local + régional).
#     On rattache chaque rôle à son périmètre.
#     """
#     user   = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="role_assignments")
#     niveau = models.CharField(max_length=16, choices=NiveauHabilitation.choices)
#     role   = models.CharField(max_length=50, choices=RoleName.choices)

#     # Périmètres (remplir selon le niveau)
#     region = models.ForeignKey("gestion.Region", on_delete=models.CASCADE, null=True, blank=True)
#     eglise = models.ForeignKey("gestion.EgliseLocale", on_delete=models.CASCADE, null=True, blank=True)
#     institut = models.ForeignKey("gestion.Institut", on_delete=models.CASCADE, null=True, blank=True)

#     class Meta:
#         indexes = [
#             models.Index(fields=["user", "niveau"]),
#         ]

#     def __str__(self):
#         cible = self.eglise or self.region or self.institut or "—"
#         return f"{self.user} - {self.get_niveau_display()} - {self.get_role_display()} ({cible})"
