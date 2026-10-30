"""Défaut S3 (audit du 25/10/2026) : supprimer une ressource/entité ne doit jamais délier des écritures validées."""
import pytest
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.models import Role, Utilisateur
from apps.core.exceptions import _traduire
from apps.core.models import Secteur
from apps.treasury.models import Transaction

MDP = "MotDePasse#2026"


@pytest.fixture
def monde(db):
    call_command("seed_rbac")
    secteur = Secteur.objects.get(code="commerce")

    def mk(nom, role):
        return Utilisateur.objects.create_user(
            email=f"{nom}@x.com", nom_utilisateur=nom, password=MDP,
            role=Role.objects.get(nom=role), secteur_principal=secteur,
        )

    return secteur, mk("gerant", "Gérant"), mk("employe", "Employé")


def _client(u):
    c = APIClient(raise_request_exception=False)
    r = c.post("/api/v1/auth/login", {"identifiant": u.email, "password": MDP}, format="json")
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    return c


def _ressource_avec_mouvement(c, secteur):
    r = c.post("/api/v1/resources/", {"nom": "Riz", "type": "stock", "secteur": secteur.id,
                                       "niveau_actuel": "100", "unite": "kg"}, format="json")
    assert r.status_code == 201, r.data
    t = c.post("/api/v1/transactions/", {"type": "mouvement_stock", "quantite": "-10", "ressource": r.data["id"],
                                          "secteur": secteur.id, "date_transaction": "2026-10-20T10:00:00Z",
                                          "reference": "M1"}, format="json")
    assert t.status_code == 201, t.data
    return r.data["id"], t.data["id"]


def test_suppression_ressource_avec_mouvement_valide_refusee_409(monde):
    secteur, gerant, employe = monde
    rid, tid = _ressource_avec_mouvement(_client(gerant), secteur)
    r = _client(employe).delete(f"/api/v1/resources/{rid}/")
    assert r.status_code == 409
    assert "référencé" in r.data["message"]
    assert Transaction.objects.get(pk=tid).ressource_id == rid  # le lien est intact


def test_contre_passation_reste_possible_apres_tentative_de_suppression(monde):
    secteur, gerant, employe = monde
    cg = _client(gerant)
    rid, tid = _ressource_avec_mouvement(cg, secteur)
    _client(employe).delete(f"/api/v1/resources/{rid}/")
    r = cg.post(f"/api/v1/transactions/{tid}/contre-passer/", {"motif": "erreur de saisie"}, format="json")
    assert r.status_code == 201, r.data


def test_ressource_sans_transaction_reste_supprimable(monde):
    secteur, gerant, _ = monde
    cg = _client(gerant)
    rid = cg.post("/api/v1/resources/", {"nom": "Vide", "type": "stock", "secteur": secteur.id,
                                          "niveau_actuel": "0", "unite": "kg"}, format="json").data["id"]
    assert cg.delete(f"/api/v1/resources/{rid}/").status_code == 204


def test_suppression_entite_liee_a_une_transaction_refusee_409(monde):
    secteur, gerant, _ = monde
    cg = _client(gerant)
    eid = cg.post("/api/v1/entities/", {"nom": "Client A", "type": "client", "secteur": secteur.id}, format="json").data["id"]
    t = cg.post("/api/v1/transactions/", {"type": "entree", "montant": "1000", "secteur": secteur.id, "entite": eid,
                                           "date_transaction": "2026-10-20T10:00:00Z", "reference": "E1"}, format="json")
    assert t.status_code == 201
    assert cg.delete(f"/api/v1/entities/{eid}/").status_code == 409
    assert Transaction.objects.get(pk=t.data["id"]).entite_id == eid


def test_django_validation_error_traduite_en_400_et_non_500():
    exc = _traduire(DjangoValidationError("Un mouvement de stock exige une ressource."))
    assert exc.status_code == 400


def test_autres_exceptions_inchangees():
    erreur = RuntimeError("bug")
    assert _traduire(erreur) is erreur
