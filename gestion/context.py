# gestion/context.py
from django.templatetags.static import static

def membre_context(request):
    """
    Expose dans tous les templates :
      - current_membre : l'objet Membre lié à l'utilisateur (ou None)
      - avatar_url     : URL de la photo du membre ou un avatar par défaut
      - display_name   : nom à afficher
      - display_role   : fonction/statut à afficher sous le nom
    """
    current_membre = None
    avatar_url = static('assets/images/avatar-1.jpg')  # fallback
    display_name = None
    display_role = "Disponible"

    if request.user.is_authenticated:
        current_membre = getattr(request.user, "membre", None)

        # Nom
        if current_membre and current_membre.nom:
            display_name = current_membre.nom
        elif request.user.get_full_name():
            display_name = request.user.get_full_name()
        else:
            display_name = request.user.username

        # Fonction / statut
        if current_membre:
            if current_membre.fonction:
                display_role = current_membre.fonction
            elif current_membre.status:
                display_role = str(current_membre.status)

            # Photo si présente
            if current_membre.photo:
                try:
                    avatar_url = current_membre.photo.url
                except Exception:
                    pass

    return {
        "current_membre": current_membre,
        "avatar_url": avatar_url,
        "display_name": display_name,
        "display_role": display_role,
    }
