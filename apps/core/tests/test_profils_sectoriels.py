"""Axe 4 : profils sectoriels — noyau commun + différences déclarées ; personnalisation contrôlée, journalisée, isolée par secteur."""
import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.management.commands.seed_rbac import SECTEURS
from apps.accounts.models import Role, Utilisateur
from apps.analytics.catalogue import INDEX
from apps.audit.models import JournalAudit
from apps.core import profils_sectoriels as P
from apps.core.models import ConfigurationSectorielle, Secteur

MDP = "MotDePasse#2026"


def test_registre_coherent_avec_le_catalogue_et_les_catalogues_internes():
    for code, p in P.PROFILS.items():
        for k in P.BASE["kpis"] + p.get("kpis", []):
            assert k in INDEX, f"{code}: indicateur inconnu {k}"
        for a in P.BASE["alertes"] + p.get("alertes", []):
            assert a in P.ALERTES, f"{code}: alerte inconnue {a}"
        for v in P.BASE["visualisations"] + p.get("visualisations", []):
            assert v in P.VISUALISATIONS, f"{code}: visualisation inconnue {v}"
        for r in P.BASE["rapports"] + p.get("rapports", []):
            assert r in P.RAPPORTS
        assert not set(p.get("modules_retires", [])) & set(P.SOCLE), f"{code}: le socle ne peut pas être retiré"
        assert set(p.get("modules_retires", [])) <= set(P.MODULES)


def test_chaque_secteur_seme_a_un_profil_dedie():
    codes = {c for c, _ in SECTEURS}
    assert codes <= set(P.PROFILS), f"secteurs sans profil : {codes - set(P.PROFILS)}"
    assert len(codes) == 15 and {"btp", "industrie", "services", "associations"} <= codes


@pytest.fixture
def ctx(db):
    call_command("seed_rbac")
    mk = lambda n, r, code: Utilisateur.objects.create_user(email=f"{n}@x.com", nom_utilisateur=n, password=MDP, role=Role.objects.get(nom=r),
                                                           secteur_principal=Secteur.objects.get(code=code))
    return mk("admin", "Administrateur", "commerce"), mk("emp", "Employé", "commerce"), mk("sante", "Gérant", "sante")


def cli(u):
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION="Bearer " + c.post("/api/v1/auth/login", {"identifiant": u.email, "password": MDP}, format="json").data["access"])
    return c


def sid(code):
    return Secteur.objects.get(code=code).id


def test_seed_idempotent_15_secteurs(db):
    call_command("seed_rbac"); call_command("seed_rbac")
    assert Secteur.objects.count() == 15


def test_lecture_configuration_par_secteur_et_vocabulaire(ctx):
    admin, emp, sante = ctx
    r = cli(emp).get(f"/api/v1/secteurs/{sid('commerce')}/configuration")
    assert r.status_code == 200 and r.data["profil"]["code"] == "commerce"
    assert r.data["vocabulaire"]["ressource"] == "Article en stock" and r.data["vocabulaire"]["tache"] == "Tâche"
    assert r.data["modules"]["tresorerie"]["socle"] is True
    assert "flux_net_30j" in r.data["kpis_actifs"] and "marge_brute" not in r.data["kpis_actifs"]
    assert any(p["id"] == "marge_brute" and p["donnees_manquantes"] for p in r.data["kpis_planifies"])
    r2 = cli(sante).get(f"/api/v1/secteurs/{sid('sante')}/configuration")
    assert r2.data["vocabulaire"]["entite"].startswith("Patient") and any(a["id"] == "peremption_proche" and a["disponible"] is False for a in r2.data["alertes"])


def test_les_modules_retires_par_le_profil_sont_inactifs_et_filtrent_les_kpi(db):
    s = Secteur.objects.create(code="services", nom="Services")
    cfg = P.configuration_effective(s)
    assert cfg["modules"]["ressources"]["actif"] is False
    assert "ressources_critiques" not in cfg["kpis_actifs"]


def test_secteur_inconnu_retombe_sur_le_profil_generique(db):
    assert P.configuration_effective(Secteur.objects.create(code="autre_x", nom="X"))["profil"]["code"] == "generique"


def test_personnalisation_par_admin_audit_et_isolation(ctx):
    admin, emp, sante = ctx
    c = cli(admin)
    corps = {"modules": {"taches": False}, "kpis_masques": ["solde_cumule"], "libelles": {"entite": "Abonné"}}
    r = c.put(f"/api/v1/secteurs/{sid('commerce')}/configuration", corps, format="json")
    assert r.status_code == 200 and r.data["modules"]["taches"]["actif"] is False and "solde_cumule" not in r.data["kpis_actifs"]
    assert r.data["vocabulaire"]["entite"] == "Abonné" and r.data["personnalise"] is True
    e = JournalAudit.objects.get(action="configuration_secteur")
    assert e.auteur_id == admin.id and e.details["apres"]["regles"]["modules"] == {"taches": False}
    assert cli(sante).get(f"/api/v1/secteurs/{sid('sante')}/configuration").data["modules"]["taches"]["actif"] is True
    assert ConfigurationSectorielle.objects.count() == 1
    assert c.put(f"/api/v1/secteurs/{sid('commerce')}/configuration", {"modules": {"taches": True}}, format="json").data["modules"]["taches"]["actif"] is True


def test_droit_d_ecriture_requis(ctx):
    admin, emp, sante = ctx
    assert cli(emp).put(f"/api/v1/secteurs/{sid('commerce')}/configuration", {"kpis_masques": []}, format="json").status_code == 403


@pytest.mark.parametrize("corps", [
    {"modules": {"tresorerie": False}}, {"modules": {"inconnu": True}}, {"modules": {"taches": "oui"}}, {"kpis_masques": ["kpi_inexistant"]},
    {"libelles": {"entite": "x"}}, {"libelles": {"entite": "a\u0000b\u0007"}}, {"libelles": {"cle_inconnue": "Valeur"}}, {"champ_surprise": 1},
])
def test_validations_strictes_aucune_ecriture_partielle(ctx, corps):
    admin, *_ = ctx
    r = cli(admin).put(f"/api/v1/secteurs/{sid('commerce')}/configuration", corps, format="json")
    assert r.status_code == 400, r.data
    assert not ConfigurationSectorielle.objects.exists() and not JournalAudit.objects.filter(action="configuration_secteur").exists()


def test_secteur_hors_perimetre_et_liste_des_profils(ctx):
    admin, emp, sante = ctx
    assert cli(sante).get(f"/api/v1/secteurs/{sid('commerce')}/configuration").status_code == 404
    r = cli(emp).get("/api/v1/profils-sectoriels")
    assert r.status_code == 200 and {p["code"] for p in r.data} == set(P.PROFILS)
