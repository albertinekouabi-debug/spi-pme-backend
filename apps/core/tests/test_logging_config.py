"""Journalisation de production : configuration valide et masquage des secrets."""
import logging
import logging.config

from spi_pme.logging_config import LOGGING, FiltreSecrets, masquer

JWT = "eyJhbGciOiJIUzI1NiJ9.eyJ1c2VyX2lkIjoxfQ.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"


def test_configuration_logging_valide():
    logging.config.dictConfig(LOGGING)  # lève une exception si la configuration est invalide
    assert logging.getLogger("apps.core").handlers or logging.getLogger("apps").handlers


def test_masquage_des_secrets():
    assert JWT not in masquer("refresh=" + JWT)
    assert "Bearer" not in masquer("Authorization: Bearer abc.def.ghi")
    assert "Secret123" not in masquer("echec connexion password=Secret123!")
    assert "mot_de_passe" in masquer("mot_de_passe: Abc12345")  # le NOM du champ reste lisible, pas sa valeur
    assert "Abc12345" not in masquer("mot_de_passe: Abc12345")
    assert masquer("Transaction 12 validee") == "Transaction 12 validee"  # un message normal est inchange


def test_le_filtre_masque_aussi_les_arguments_de_format():
    rec = logging.LogRecord("apps.x", logging.INFO, "f.py", 1, "jeton %s", (JWT,), None)
    assert FiltreSecrets().filter(rec) is True
    assert JWT not in rec.getMessage()
