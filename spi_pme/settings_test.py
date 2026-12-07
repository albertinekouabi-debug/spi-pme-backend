"""Réglages de tests strictement isolés des bases applicatives."""
import os

os.environ["DJANGO_SKIP_DOTENV"] = "True"
os.environ["DJANGO_DEBUG"] = "True"
os.environ["DJANGO_SECRET_KEY"] = "spi-pme-test-only-key-" + "x" * 32

from .settings import *  # noqa: E402,F401,F403
from django.core.exceptions import ImproperlyConfigured  # noqa: E402

# Le client de test Django parle en HTTP : pas de redirection HTTPS ni de cookies « secure ».
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

_test_database = DATABASES["default"]
if os.environ.get("SPI_PME_TEST_DATABASE") != "1":
    raise ImproperlyConfigured("Définir SPI_PME_TEST_DATABASE=1 pour autoriser les tests.")
if (
    _test_database["NAME"] != "spi_pme_test_security"
    or _test_database["USER"] != "spi_test"
    or _test_database["HOST"] != "127.0.0.1"
    or _test_database["PORT"] != "55432"
):
    raise ImproperlyConfigured(
        "Les tests de sécurité exigent exclusivement spi_pme_test_security "
        "sur le PostgreSQL isolé 127.0.0.1:55432 avec spi_test."
    )
