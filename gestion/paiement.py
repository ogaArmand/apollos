# services/paiement.py
import secrets

def generate_reference(prefix="EEA"):
    return f"{prefix}{secrets.token_hex(8)}".upper()

def initier_paiement_mobile(inscription, mode, montant, telephone):
    """
    À remplacer par l’appel réel au PSP (Orange/MoMo/CinetPay/PayDunya/…) :
    - créer la transaction
    - obtenir reference + éventuellement un redirect_url (carte)
    """
    ref = generate_reference("MOB")
    # simulateur :
    return {"reference": ref, "redirect_url": None, "payload": {"phone": telephone, "mode": mode, "amount": montant}}
