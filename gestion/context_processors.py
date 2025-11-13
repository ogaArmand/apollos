
from django.apps import apps



def sidebar_permissions(request):
    """
    Génère les URLs des modèles auxquels l'utilisateur a accès.
    Vérifie tous les modèles du projet.
    """
    user = request.user
    result = {}

    if not user.is_authenticated:
        return {"permitted_models": result}

    # Parcours tous les modèles installés
    for model in apps.get_models():
        perm = f"{model._meta.app_label}.view_{model._meta.model_name}"
      
        if user.has_perm(perm):
          
            # Construit le nom de l'URL standard list
         
            url_name = f"{model._meta.model_name}_list"
           
            result[model._meta.verbose_name_plural] = url_name

    return {"permitted_models": result}
