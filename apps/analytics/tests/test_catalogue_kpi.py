"""Axe 3 : catalogue d'indicateurs documenté, KPI opérationnels et qualité des données."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, Utilisateur
from apps.analytics import catalogue, kpi
from apps.core.models import Secteur
from apps.registry.models import Entite
from apps.tasks.models import Tache
from apps.treasury.models import Facture, Transaction

MDP = "MotDePasse#2026"
CHAMPS = {"id", "nom", "categorie", "formule", "unite", "periode", "source_donnees", "regle_validation", "disponibilite", "donnees_manquantes", "endpoint"}


@pytest.fixture
def ctx(db):
    call_command("seed_rbac")
    s = Secteur.objects.get(code="commerce")
    mk = lambda n, r: Utilisateur.objects.create_user(email=f"{n}@x.com", nom_utilisateur=n, password=MDP, role=Role.objects.get(nom=r), secteur_principal=s)
    return s, mk("gerant", "Gérant"), mk("employe", "Employé"), mk("audit", "Auditeur")


def cli(u):
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION="Bearer " + c.post("/api/v1/auth/login", {"identifiant": u.email, "password": MDP}, format="json").data["access"])
    return c


def tx(s, type_, montant, jours=1, devise="XAF", statut="validee"):
    return Transaction.objects.create(type=type_, montant=Decimal(montant), secteur=s, devise=devise, statut=statut,
                                      date_transaction=timezone.now() - timedelta(days=jours), reference=f"R{Transaction.objects.count()}")


def test_chaque_indicateur_est_entierement_documente():
    ids = [d["id"] for d in catalogue.DEFINITIONS]
    assert len(ids) == len(set(ids))
    for d in catalogue.DEFINITIONS:
        assert set(d) == CHAMPS, d["id"]
        assert all(d[c] for c in ("nom", "formule", "unite", "periode", "source_donnees", "regle_validation")), d["id"]
        if d["disponibilite"] == catalogue.DISPONIBLE:
            assert d["endpoint"] and not d["donnees_manquantes"]
        else:
            assert d["endpoint"] is None and d["donnees_manquantes"], d["id"]


def test_la_documentation_ne_peut_pas_diverger_du_code(ctx):
    s, *_ = ctx
    calcules = set(kpi.calculer_kpis(s, timezone.now().date())) - {"periode_precedente"}
    calcules |= set(catalogue.kpis_operationnels(s, timezone.now().date()))
    absents = calcules - set(catalogue.INDEX)
    assert not absents, f"indicateurs calculés mais non documentés : {absents}"


def test_endpoint_catalogue_et_permissions(ctx):
    s, g, e, a = ctx
    r = cli(a).get("/api/v1/analytics/catalogue")
    assert r.status_code == 200 and len(r.data["indicateurs"]) >= 15
    assert cli(e).get("/api/v1/analytics/catalogue").status_code == 403


def test_kpis_operationnels_valeurs_et_refus_de_conclure_sur_peu_de_donnees(ctx):
    s, g, *_ = ctx
    auj = timezone.now().date()
    for i in range(6):
        Tache.objects.create(titre=f"T{i}", secteur=s, echeance=auj - timedelta(days=2 + i), statut="terminee" if i < 4 else "a_faire")
    Tache.objects.create(titre="annulee", secteur=s, echeance=auj - timedelta(days=3), statut="annulee")
    Tache.objects.create(titre="sans echeance", secteur=s, statut="a_faire")
    r = cli(g).get(f"/api/v1/analytics/kpis-operationnels?secteur={s.id}")
    assert r.status_code == 200
    assert r.data["taches_en_retard"]["valeur"] == "2.00"
    t = r.data["taux_execution_taches_30j"]
    assert t["nb_elements"] == 6 and t["valeur"] == round(4 / 6 * 100, 1)
    s2 = Secteur.objects.create(code="vide", nom="Vide")
    assert catalogue.kpis_operationnels(s2, auj)["taux_execution_taches_30j"]["valeur"] is None


def test_qualite_donnees_detecte_les_devises_multiples(ctx):
    s, g, *_ = ctx
    tx(s, "entree", "1000"); tx(s, "entree", "500", devise="EUR")
    r = cli(g).get(f"/api/v1/analytics/qualite?secteur={s.id}")
    assert r.status_code == 200 and r.data["fiable"] is False
    assert r.data["avertissements"][0]["code"] == "devises_multiples" and r.data["avertissements"][0]["gravite"] == "bloquant"


def test_qualite_donnees_cas_propre_et_autres_controles(ctx):
    s, g, *_ = ctx
    assert catalogue.qualite_donnees(s)["fiable"] is True and not catalogue.qualite_donnees(s)["avertissements"]
    Facture.objects.create(numero="F1", montant=Decimal("100"), secteur=s, statut="emise", entite=Entite.objects.create(nom="C", type="client", secteur=s))
    old = tx(s, "entree", "10", statut="brouillon"); Transaction.objects.filter(pk=old.pk).update(date_creation=timezone.now() - timedelta(days=10))
    codes = {a["code"] for a in catalogue.qualite_donnees(s)["avertissements"]}
    assert {"factures_sans_echeance", "brouillons_anciens"} <= codes
    assert catalogue.qualite_donnees(s)["fiable"] is True


def test_secteur_hors_perimetre_refuse(ctx):
    s, g, *_ = ctx
    autre = Secteur.objects.create(code="autre", nom="Autre")
    assert cli(g).get(f"/api/v1/analytics/qualite?secteur={autre.id}").status_code == 403
