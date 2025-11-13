# security/management/commands/bootstrap_roles.py
from django.core.management.base import BaseCommand
from django.contrib.auth.models import Permission
from security.models import Role

ROLE_DEFS = [
    # code, label, niveau, permissions (app_label.codename)
    ("secretaire_national", "Secrétaire national", "national", [
        "gestion.add_documentdemande", "gestion.change_documentdemande", "gestion.view_documentdemande",
        "gestion.delete_documentdemande",
    ]),
    ("president_regional", "Président régional", "regional", [
        "gestion.view_documentdemande", "gestion.change_documentdemande",
    ]),
    ("assistante_locale", "Assistante locale", "local", [
        "gestion.add_documentdemande", "gestion.view_documentdemande",
    ]),
    # ... complète avec tes besoins
]

class Command(BaseCommand):
    help = "Crée les rôles et assigne les permissions standards"

    def handle(self, *args, **options):
        for code, label, niveau, perms in ROLE_DEFS:
            role, _ = Role.objects.get_or_create(code=code, defaults={"label": label, "niveau": niveau})
            role.permissions.clear()
            for fullcode in perms:
                app_label, codename = fullcode.split(".")
                try:
                    p = Permission.objects.get(content_type__app_label=app_label, codename=codename.split(".")[-1])
                    role.permissions.add(p)
                except Permission.DoesNotExist:
                    self.stdout.write(self.style.WARNING(f"Permission introuvable: {fullcode}"))
            role.save()
            self.stdout.write(self.style.SUCCESS(f"OK: {label}"))
