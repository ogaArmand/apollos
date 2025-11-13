# mouvements/services.py
from django.db import transaction
from django.utils import timezone
from django.db.models import F
from gestion.models import MouvementMembre

class MouvementError(ValueError): ...
class StatutInvalide(MouvementError): ...
class AccesRefuse(MouvementError): ...

@transaction.atomic
def emettre_recommandation(mvt_id, numero=None, date=None, fichier=None, user=None):
    m = (MouvementMembre.objects.select_for_update()
         .select_related("membre").get(pk=mvt_id))
    if m.statut not in [m.Status.BROUILLON, m.Status.RECOMMANDATION_EMISE]:
        raise StatutInvalide("Statut invalide pour émettre une recommandation.")
    if numero: m.numero_lettre = numero
    m.date_recommandation = date or m.date_recommandation or timezone.now().date()
    if fichier: m.fichier_lettre = fichier
    m.statut = m.Status.EN_ATTENTE_ACCUSE
    m.save(update_fields=["numero_lettre","date_recommandation","fichier_lettre","statut"])
    return m

@transaction.atomic
def accuser_reception(mvt_id, user):
    m = (MouvementMembre.objects.select_for_update()
         .select_related("membre").get(pk=mvt_id))
    if m.statut not in [m.Status.EN_ATTENTE_ACCUSE, m.Status.DEMANDE_VALIDEE, m.Status.RECOMMANDATION_EMISE]:
        raise StatutInvalide("Statut invalide pour accuser réception.")
    m.statut = m.Status.ACCUSE_RECEPTION
    m.accuse_reception_at = timezone.now()
    m.accuse_reception_par = user
    m.save(update_fields=["statut","accuse_reception_at","accuse_reception_par"])
    if m.type_mouvement == m.TypeMouvement.DEFINITIF:
        appliquer_changement_eglise_locked(m, user)
    return m

def appliquer_changement_eglise_locked(m, user=None):
    if m.effectue:
        return
    updated = False
    for attr in ("eglise","eglise_locale","eglise_actuelle"):
        if hasattr(m.membre, attr):
            setattr(m.membre, attr, m.eglise_destination)
            m.membre.save(update_fields=[attr])
            updated = True
            break
    m.statut = m.Status.VALIDE
    m.effectue = True
    m.effectue_at = timezone.now()
    m.effectue_par = user
    m.save(update_fields=["statut","effectue","effectue_at","effectue_par"])

@transaction.atomic
def demander_transfert(mvt_id, nouvelle_eglise, user, motif=None):
    m = MouvementMembre.objects.select_for_update().get(pk=mvt_id)
    if m.statut not in [m.Status.EN_ATTENTE_ACCUSE, m.Status.RECOMMANDATION_EMISE]:
        raise StatutInvalide("Statut invalide pour demander un transfert.")
    if nouvelle_eglise == m.eglise_source:
        raise MouvementError("La nouvelle église ne peut pas être la source.")
    m.eglise_destination_souhaitee = nouvelle_eglise
    m.statut = m.Status.DEMANDE_TRANSFERT
    m.demande_transfert_at = timezone.now()
    m.demande_transfert_par = user
    if motif: m.motif = motif
    m.save(update_fields=[
        "eglise_destination_souhaitee","statut",
        "demande_transfert_at","demande_transfert_par","motif"
    ])
    return m

@transaction.atomic
def valider_demande_transfert(mvt_id, user):
    m = MouvementMembre.objects.select_for_update().get(pk=mvt_id)
    if m.statut != m.Status.DEMANDE_TRANSFERT:
        raise StatutInvalide("Aucune demande de transfert à valider.")
    if not m.eglise_destination_souhaitee:
        raise MouvementError("Aucune église souhaitée définie.")
    m.eglise_destination = m.eglise_destination_souhaitee
    m.eglise_destination_souhaitee = None
    m.statut = m.Status.DEMANDE_VALIDEE
    m.demande_validation_at = timezone.now()
    m.demande_validation_par = user
    m.save(update_fields=[
        "eglise_destination","eglise_destination_souhaitee",
        "statut","demande_validation_at","demande_validation_par"
    ])
    return m
