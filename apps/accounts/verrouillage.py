"""
Verrouillage temporaire d'un COMPTE après des échecs de connexion répétés.

Complète la limitation de débit par IP (`throttle_scope = "auth"`), qui ne protège pas contre une
attaque répartie sur plusieurs adresses. État conservé dans le cache Django : avec plusieurs processus
(gunicorn -w N), configurer un cache partagé (variable REDIS_URL, voir settings.py) ; avec un cache
local par processus, la protection reste valable mais le compteur est propre à chaque processus.
"""
from django.core.cache import cache

MAX_ECHECS = 8
DUREE_VERROUILLAGE_S = 15 * 60


def _cle(identifiant: str) -> str:
    return "verrou-connexion:" + (identifiant or "").strip().lower()[:150]


def est_verrouille(identifiant: str) -> bool:
    return (cache.get(_cle(identifiant)) or 0) >= MAX_ECHECS


def enregistrer_echec(identifiant: str) -> int:
    cle = _cle(identifiant)
    try:
        return cache.incr(cle)
    except ValueError:
        if cache.add(cle, 1, timeout=DUREE_VERROUILLAGE_S):
            return 1
        return cache.incr(cle)


def reinitialiser(identifiant: str) -> None:
    cache.delete(_cle(identifiant))
