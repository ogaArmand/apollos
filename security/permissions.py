from django.http import Http404
from gestion.utils_scope import resolve_user_scope_level, resolve_user_eglise

def ensure_involved_or_404(user, mouvement, resolve_user_eglise):
    e_user = resolve_user_eglise(user)
    print(e_user)
    if not e_user:
        raise Http404("Aucune église associée à votre compte.")
    if e_user not in (mouvement.eglise_source, mouvement.eglise_destination):
        
        if resolve_user_scope_level(user) != "national":
            raise Http404("Vous n’êtes pas autorisé à consulter ce mouvement.")
