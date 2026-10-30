"""M1 (audit du 25/10/2026) : la devise par défaut est XAF (CEMAC), plus XOF (UEMOA) ; migration explicite des données."""
import io

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.models import Role, Utilisateur
from apps.audit.models import JournalAudit
from apps.core.devise import devise_par_defaut
from apps.core.models import ParametreSysteme, Secteur
from apps.treasury.models import Transaction

MDP = "MotDePasse#2026"


def test_devise_par_defaut_est_xaf():
    assert devise_par_defaut() == "XAF"


@pytest.fixture
def ctx(db):
    call_command("seed_rbac")
    s = Secteur.objects.get(code="commerce")
    g = Utilisateur.objects.create_user(email="g@x.com", nom_utilisateur="g", password=MDP,
                                        role=Role.objects.get(nom="Gérant"), secteur_principal=s)
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION="Bearer " + c.post("/api/v1/auth/login",
                  {"identifiant": g.email, "password": MDP}, format="json").data["access"])
    return c, s


def test_transaction_creee_sans_devise_est_en_xaf(ctx):
    c, s = ctx
    r = c.post("/api/v1/transactions/", {"type": "entree", "montant": "1000", "secteur": s.id,
                                          "date_transaction": "2026-10-20T10:00:00Z", "reference": "D1"}, format="json")
    assert r.status_code == 201 and r.data["devise"] == "XAF"


def test_kpi_exposent_xaf(ctx):
    c, s = ctx
    r = c.get(f"/api/v1/analytics/kpis?secteur={s.id}")
    assert r.status_code == 200
    assert "XOF" not in str(r.data) and "XAF" in str(r.data)


def test_seed_conformite_en_xaf(db):
    call_command("seed_parametres_conformite")
    p = ParametreSysteme.objects.get(cle="conformite.seuil_declaration_especes_cemac")
    assert p.valeur["devise"] == "XAF" and p.valeur["montant"] == 5_000_000


def test_commande_migrer_devise_simulation_puis_application(ctx):
    c, s = ctx
    c.post("/api/v1/transactions/", {"type": "entree", "montant": "1000", "secteur": s.id, "devise": "XOF",
                                      "date_transaction": "2026-10-20T10:00:00Z", "reference": "OLD"}, format="json")
    assert Transaction.objects.filter(devise="XOF").count() == 1
    sortie = io.StringIO()
    call_command("migrer_devise", "--de", "XOF", "--vers", "XAF", stdout=sortie)  # simulation
    assert Transaction.objects.filter(devise="XOF").count() == 1 and "Simulation" in sortie.getvalue()
    call_command("migrer_devise", "--de", "XOF", "--vers", "XAF", "--appliquer", stdout=io.StringIO())
    assert Transaction.objects.filter(devise="XOF").count() == 0
    assert JournalAudit.objects.filter(action="migration_devise").count() == 1
