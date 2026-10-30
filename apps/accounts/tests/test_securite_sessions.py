"""Correctifs de l'audit du 25/10/2026 : S1 (IP / verrouillage) et S2 (révocation des sessions)."""
import hashlib
import secrets
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import verrouillage
from apps.accounts.models import Role, TokenReinitialisationMotDePasse, Utilisateur
from apps.core.models import Secteur

MDP = "MotDePasse#2026"
NOUVEAU = "NouveauMdp#9876x"


@pytest.fixture(autouse=True)
def _cache_propre():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def user(db):
    secteur = Secteur.objects.create(code="commerce", nom="Commerce")
    role = Role.objects.create(nom="Gérant")
    return Utilisateur.objects.create_user(
        email="m@x.com", nom_utilisateur="m", password=MDP, role=role, secteur_principal=secteur
    )


def _login(client, identifiant="m", mdp=MDP, **extra):
    return client.post("/api/v1/auth/login", {"identifiant": identifiant, "password": mdp}, format="json", **extra)


class TestThrottleNonContournable:
    def test_xff_variable_ne_contourne_plus_la_limite(self, user):
        c = APIClient()
        codes = [
            _login(c, mdp="faux", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR=f"1.2.3.{i}").status_code
            for i in range(14)
        ]
        assert 429 in codes, codes

    def test_adresse_ip_journalisee_ignore_xff_sans_proxy_de_confiance(self, user):
        from apps.accounts.models import TentativeConnexion
        _login(APIClient(), mdp="faux", REMOTE_ADDR="10.0.0.9", HTTP_X_FORWARDED_FOR="6.6.6.6")
        assert TentativeConnexion.objects.latest("id").adresse_ip == "10.0.0.9"


class TestVerrouillageCompte:
    def test_verrouillage_apres_trop_d_echecs_meme_depuis_des_ip_differentes(self, user):
        c = APIClient()
        for i in range(verrouillage.MAX_ECHECS):
            # une IP distincte par essai : la limite par IP n'intervient jamais
            r = _login(c, mdp="faux", REMOTE_ADDR=f"10.1.0.{i + 1}")
            assert r.status_code == 400
        r = _login(c, mdp=MDP, REMOTE_ADDR="10.1.1.1")  # même le BON mot de passe est refusé
        assert r.status_code == 429

    def test_reussite_reinitialise_le_compteur(self, user):
        c = APIClient()
        for i in range(verrouillage.MAX_ECHECS - 1):
            _login(c, mdp="faux", REMOTE_ADDR=f"10.2.0.{i + 1}")
        assert _login(c, REMOTE_ADDR="10.2.1.1").status_code == 200
        for i in range(verrouillage.MAX_ECHECS - 1):
            assert _login(c, mdp="faux", REMOTE_ADDR=f"10.2.2.{i + 1}").status_code == 400

    def test_identifiants_inconnus_verrouilles_aussi_pas_d_enumeration(self, user):
        c = APIClient()
        for i in range(verrouillage.MAX_ECHECS):
            _login(c, identifiant="fantome", mdp="x", REMOTE_ADDR=f"10.3.0.{i + 1}")
        assert _login(c, identifiant="fantome", mdp="x", REMOTE_ADDR="10.3.1.1").status_code == 429


class TestRevocationDesSessions:
    def test_refresh_revoque_apres_changement_de_mot_de_passe(self, user):
        c = APIClient()
        r = _login(c)
        access, refresh = r.data["access"], r.data["refresh"]
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        ch = c.post("/api/v1/me/change-password",
                    {"ancien_mot_de_passe": MDP, "nouveau_mot_de_passe": NOUVEAU}, format="json")
        assert ch.status_code == 200
        assert APIClient().post("/api/v1/auth/refresh", {"refresh": refresh}, format="json").status_code == 401

    def test_refresh_revoque_apres_reinitialisation(self, user):
        r = _login(APIClient())
        refresh = r.data["refresh"]
        brut = secrets.token_urlsafe(32)
        TokenReinitialisationMotDePasse.objects.create(
            utilisateur=user, token_hash=hashlib.sha256(brut.encode()).hexdigest(),
            date_expiration=timezone.now() + timedelta(hours=1),
        )
        rr = APIClient().post("/api/v1/auth/password-reset/confirm",
                              {"token": brut, "nouveau_mot_de_passe": NOUVEAU}, format="json")
        assert rr.status_code == 200
        assert APIClient().post("/api/v1/auth/refresh", {"refresh": refresh}, format="json").status_code == 401

    def test_nouvelle_connexion_possible_apres_revocation(self, user):
        c = APIClient()
        _login(c)
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {_login(APIClient()).data['access']}")
        c.post("/api/v1/me/change-password", {"ancien_mot_de_passe": MDP, "nouveau_mot_de_passe": NOUVEAU}, format="json")
        r = _login(APIClient(), mdp=NOUVEAU)
        assert r.status_code == 200
        assert APIClient().post("/api/v1/auth/refresh", {"refresh": r.data["refresh"]}, format="json").status_code == 200
