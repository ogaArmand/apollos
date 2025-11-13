# security/auth_backend.py
from django.contrib.auth.backends import ModelBackend

class RoleBackend(ModelBackend):
    """
    Autorise une permission si l'utilisateur a un RoleAssignment actif
    possédant cette permission (via Role.permissions).
    On ne tient pas compte ici du périmètre (déjà géré par VisibilityMixin).
    """
    def has_perm(self, user_obj, perm, obj=None):
        if super().has_perm(user_obj, perm, obj):
            return True
        if not user_obj.is_authenticated:
            return False
        return user_obj.role_assignments.filter(
            actif=True,
            role__permissions__codename=perm.split(".")[-1],
            role__permissions__content_type__app_label=perm.split(".")[0],
        ).exists()
