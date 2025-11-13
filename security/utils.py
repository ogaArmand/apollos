# security/utils.py
def infer_scope_from_user(user):
    """
    Retourne le (level, region_id, eglise_id, institut_id) ‘par défaut’
    à partir du premier RoleAssignment actif. Tu peux raffiner selon ton UX.
    """
    ra = user.role_assignments.filter(actif=True).select_related("region", "eglise", "institut").first()
    if not ra:
        return ("national", None, None, None)
    return (ra.niveau, getattr(ra.region, "id", None), getattr(ra.eglise, "id", None), getattr(ra.institut, "id", None))
