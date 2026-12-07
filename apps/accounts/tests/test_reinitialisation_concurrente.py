from concurrent.futures import ThreadPoolExecutor
import hashlib
from threading import Barrier

import pytest
from django.db import close_old_connections, connection
from rest_framework.test import APIClient

from apps.accounts.models import Role, TokenReinitialisationMotDePasse, Utilisateur
from apps.core.models import Secteur


def _confirmer(token, mot_de_passe, barriere):
    close_old_connections()
    try:
        barriere.wait(timeout=20)
        response = APIClient().post(
            "/api/v1/auth/password-reset/confirm",
            {"token": token, "nouveau_mot_de_passe": mot_de_passe},
            format="json",
        )
        return response.status_code
    finally:
        close_old_connections()


@pytest.mark.django_db(transaction=True)
def test_un_seul_de_deux_reinitialisations_concurrentes_consomme_le_token():
    assert connection.vendor == "postgresql", "Ce test exige PostgreSQL avec connexions indépendantes."
    secteur = Secteur.objects.create(code="commerce", nom="Commerce")
    role = Role.objects.create(nom="Gérant")
    utilisateur = Utilisateur.objects.create_user(
        email="reset-concurrent@spipme.test",
        nom_utilisateur="reset_concurrent",
        password="AncienMotDePasse#2026",
        role=role,
        secteur_principal=secteur,
    )
    token_brut = "jeton-concurrent-de-test"
    TokenReinitialisationMotDePasse.objects.create(
        utilisateur=utilisateur,
        token_hash=hashlib.sha256(token_brut.encode()).hexdigest(),
    )
    barriere = Barrier(2)

    with ThreadPoolExecutor(max_workers=2) as pool:
        resultats = list(pool.map(
            lambda mot_de_passe: _confirmer(token_brut, mot_de_passe, barriere),
            ("PremierMotDePasse#2026", "SecondMotDePasse#2026"),
        ))

    assert sorted(resultats) == [200, 400]
    token.refresh_from_db()
    utilisateur.refresh_from_db()
    assert token.utilise_le is not None
    assert utilisateur.check_password("PremierMotDePasse#2026") != utilisateur.check_password("SecondMotDePasse#2026")
