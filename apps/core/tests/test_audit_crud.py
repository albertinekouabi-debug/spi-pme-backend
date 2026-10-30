"""N4/N5 (audit du 25/10/2026) : création, modification et suppression via l'API laissent une trace dans le journal."""
import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.models import Role, Utilisateur
from apps.audit.models import JournalAudit
from apps.core.models import Secteur

MDP = "MotDePasse#2026"


@pytest.fixture
def ctx(db):
    call_command("seed_rbac")
    secteur = Secteur.objects.get(code="commerce")
    g = Utilisateur.objects.create_user(email="g@x.com", nom_utilisateur="g", password=MDP,
                                        role=Role.objects.get(nom="Gérant"), secteur_principal=secteur)
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION="Bearer " + c.post("/api/v1/auth/login",
                  {"identifiant": g.email, "password": MDP}, format="json").data["access"])
    return c, secteur, g


def _actions():
    return list(JournalAudit.objects.values_list("action", flat=True))


def test_creation_directe_validee_d_une_transaction_est_journalisee(ctx):
    c, s, g = ctx
    r = c.post("/api/v1/transactions/", {"type": "entree", "montant": "2500", "secteur": s.id,
                                          "date_transaction": "2026-10-20T10:00:00Z", "reference": "A1"}, format="json")
    assert r.status_code == 201
    e = JournalAudit.objects.get(action="creation_transaction")
    assert e.auteur_id == g.id and e.cible_id == str(r.data["id"]) and e.module == "treasury"
    assert e.details["apres"]["montant"] == "2500.00" or e.details["apres"]["montant"] == "2500"
    assert e.details["apres"]["statut"] == "validee"


def test_modification_enregistre_le_diff_champ_par_champ(ctx):
    c, s, _ = ctx
    r = c.post("/api/v1/resources/", {"nom": "Riz", "type": "stock", "secteur": s.id, "niveau_actuel": "100",
                                       "unite": "kg", "seuil_critique": "10", "seuil_alerte": "30"}, format="json")
    rid = r.data["id"]
    p = c.patch(f"/api/v1/resources/{rid}/", {"nom": "Riz long"}, format="json",
                HTTP_IF_MATCH=f'"{r.data["version"]}"')
    assert p.status_code == 200, p.data
    e = JournalAudit.objects.get(action="modification_ressource")
    assert e.details["modifications"]["nom"] == ["Riz", "Riz long"]
    assert "unite" not in e.details["modifications"]  # seuls les champs réellement modifiés figurent


def test_suppression_et_suppression_refusee_sont_journalisees(ctx):
    c, s, _ = ctx
    libre = c.post("/api/v1/resources/", {"nom": "Libre", "type": "stock", "secteur": s.id,
                                           "niveau_actuel": "0", "unite": "kg"}, format="json").data["id"]
    lie = c.post("/api/v1/resources/", {"nom": "Lié", "type": "stock", "secteur": s.id,
                                         "niveau_actuel": "50", "unite": "kg"}, format="json").data["id"]
    c.post("/api/v1/transactions/", {"type": "mouvement_stock", "quantite": "-1", "ressource": lie, "secteur": s.id,
                                      "date_transaction": "2026-10-20T10:00:00Z", "reference": "M"}, format="json")
    assert c.delete(f"/api/v1/resources/{libre}/").status_code == 204
    assert c.delete(f"/api/v1/resources/{lie}/").status_code == 409
    supp = JournalAudit.objects.get(action="suppression_ressource")
    assert supp.cible_id == str(libre) and supp.details["supprime"]["nom"] == "Libre"
    ref = JournalAudit.objects.get(action="suppression_refusee_ressource")
    assert ref.resultat == "echec" and ref.cible_id == str(lie)


def test_donnees_de_contact_jamais_copiees_dans_le_journal(ctx):
    c, s, _ = ctx
    c.post("/api/v1/entities/", {"nom": "Client A", "type": "client", "secteur": s.id,
                                  "telephone": "060000000", "email": "secret@client.cg"}, format="json")
    e = JournalAudit.objects.get(action="creation_entite")
    texte = str(e.details)
    assert "060000000" not in texte and "secret@client.cg" not in texte
