"""
Fuseau métier (audit du 25/10/2026, S7). Les dates sont STOCKÉES en UTC (settings.TIME_ZONE) mais les notions
comptables « jour d'une écriture » et « période clôturée » se comprennent dans le fuseau de l'activité
(Afrique/Brazzaville, UTC+1) : une écriture saisie à 00h30 locale appartient au nouveau jour, même si elle vaut
23h30 UTC la veille.
"""
import datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone


def fuseau_metier() -> ZoneInfo:
    return ZoneInfo(getattr(settings, "FUSEAU_METIER", "Africa/Brazzaville"))


def jour_local(valeur) -> datetime.date:
    """Jour calendaire (fuseau métier) d'un datetime ; une `date` simple est renvoyée telle quelle."""
    if isinstance(valeur, datetime.datetime):
        if timezone.is_naive(valeur):
            valeur = timezone.make_aware(valeur, fuseau_metier())
        return valeur.astimezone(fuseau_metier()).date()
    return valeur


def aujourdhui_local() -> datetime.date:
    return jour_local(timezone.now())


def debut_du_jour(jour: datetime.date) -> datetime.datetime:
    """Minuit local (aware) du jour donné ; sert de borne exclusive : `date_transaction < debut_du_jour(J + 1)`."""
    return datetime.datetime.combine(jour, datetime.time.min, tzinfo=fuseau_metier())
