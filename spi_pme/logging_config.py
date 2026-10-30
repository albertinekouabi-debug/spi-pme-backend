"""
Journalisation de production (audit du 25/10/2026, point « LOGGING absent »).

* Sortie standard (collectée par Docker / systemd / le service d'hébergement), niveau réglable : DJANGO_LOG_LEVEL (défaut INFO).
* Un filtre masque systématiquement les secrets qui pourraient se glisser dans un message (jeton JWT, en-tête
  Authorization, mot de passe) : une trace d'erreur ne doit jamais devenir une fuite d'identifiants.
* `django.request` journalise les erreurs 5xx ; `django.security` les alertes de sécurité ; les modules de l'application
  (`apps.*`) suivent le niveau global.
"""
import logging
import os
import re

_MOTIFS = [
    (re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}"), "[JWT-MASQUE]"),
    (re.compile(r"(?i)(authorization\s*[:=]\s*)(bearer\s+)?\S+"), r"\1[MASQUE]"),
    (re.compile(r"(?i)\b(password|mot_de_passe|passwd|secret|token)\b(\s*[=:]\s*)[^\s,;&\"']+"), r"\1\2[MASQUE]"),
]


def masquer(texte: str) -> str:
    for motif, remplacement in _MOTIFS:
        texte = motif.sub(remplacement, texte)
    return texte


class FiltreSecrets(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = masquer(record.getMessage())
            record.args = ()
        except Exception:  # un filtre de journal ne doit jamais faire échouer l'application
            pass
        return True


NIVEAU = os.environ.get("DJANGO_LOG_LEVEL", "INFO").upper()

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"secrets": {"()": "spi_pme.logging_config.FiltreSecrets"}},
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s %(name)s : %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard", "filters": ["secrets"]},
    },
    "root": {"handlers": ["console"], "level": NIVEAU},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "apps": {"handlers": ["console"], "level": NIVEAU, "propagate": False},
    },
}
