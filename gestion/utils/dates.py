# apps/gestion/utils/dates.py
from datetime import date, timedelta
from django.utils import timezone

def last_sunday(today=None):
    """
    Retourne la date (localdate) du dernier dimanche (<= aujourd'hui).
    """
    if today is None:
        today = timezone.localdate()
    # weekday(): lundi=0 ... dimanche=6
    delta = (today.weekday() - 6) % 7  # nb de jours depuis le dernier dimanche
    return today - timedelta(days=delta)

def next_sunday(from_date=None):
    """
    Retourne la date du dimanche suivant (strictement après from_date).
    """
    if from_date is None:
        from_date = timezone.localdate()
    return last_sunday(from_date) + timedelta(days=7)


def previous_month_bounds(ref: date | None = None):
    """
    Renvoie (start, end_excl) pour le MOIS PRECEDENT.
    start = 1er jour du mois précédent
    end_excl = 1er jour du mois courant (borne haute exclusive, pratique pour __lt)
    """
    ref = ref or date.today()
    first_of_this_month = ref.replace(day=1)
    end_excl = first_of_this_month
    last_month_last_day = first_of_this_month - timedelta(days=1)
    start = last_month_last_day.replace(day=1)
    return start, end_excl
