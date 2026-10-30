"""N6 (clôture de période pilotable) et S7 (jour comptable dans le fuseau métier), audit du 25/10/2026."""
import datetime

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.models import Role, Utilisateur
from apps.audit.models import JournalAudit
from apps.core.fuseau import aujourdhui_local, jour_local
from apps.core.models import Secteur
from apps.treasury import workflow

MDP = "MotDePasse#2026"


@pytest.fixture
def ctx(db):
    call_command("seed_rbac")
    s = Secteur.objects.get(code="commerce")
    mk = lambda n, r: Utilisateur.objects.create_user(email=f"{n}@x.com", nom_utilisateur=n, password=MDP,
                                                     role=Role.objects.get(nom=r), secteur_principal=s)
    return s, mk("gerant", "Gérant"), mk("employe", "Employé")


def _c(u):
    c = APIClient(raise_request_exception=False)
    c.credentials(HTTP_AUTHORIZATION="Bearer " + c.post("/api/v1/auth/login",
                  {"identifiant": u.email, "password": MDP}, format="json").data["access"])
    return c


def test_gerant_cloture_puis_ecriture_datee_dans_la_periode_refusee(ctx):
    s, g, _ = ctx
    c = _c(g)
    r = c.post(f"/api/v1/secteurs/{s.id}/cloturer", {"date_cloture": "2026-09-30"}, format="json")
    assert r.status_code == 200 and r.data["date_cloture"] == "2026-09-30"
    t = c.post("/api/v1/transactions/", {"type": "entree", "montant": "100", "secteur": s.id,
                                          "date_transaction": "2026-09-15T10:00:00Z", "reference": "X"}, format="json")
    assert t.status_code == 400 and "clôturée" in str(t.data)
    e = JournalAudit.objects.get(action="cloture_periode")
    assert e.details["nouvelle_date_cloture"] == "2026-09-30" and e.auteur_id == g.id


def test_employe_sans_permission_refuse(ctx):
    s, _, e = ctx
    assert _c(e).post(f"/api/v1/secteurs/{s.id}/cloturer", {"date_cloture": "2026-09-30"}, format="json").status_code == 403


def test_cloture_future_ou_regressive_refusee(ctx):
    s, g, _ = ctx
    c = _c(g)
    futur = (aujourdhui_local() + datetime.timedelta(days=5)).isoformat()
    assert c.post(f"/api/v1/secteurs/{s.id}/cloturer", {"date_cloture": futur}, format="json").status_code == 400
    c.post(f"/api/v1/secteurs/{s.id}/cloturer", {"date_cloture": "2026-09-30"}, format="json")
    assert c.post(f"/api/v1/secteurs/{s.id}/cloturer", {"date_cloture": "2026-09-01"}, format="json").status_code == 400


def test_cloture_refusee_s_il_reste_des_brouillons(ctx):
    s, g, _ = ctx
    c = _c(g)
    c.post("/api/v1/transactions/", {"type": "entree", "montant": "10", "secteur": s.id, "statut": "brouillon",
                                      "date_transaction": "2026-09-10T10:00:00Z", "reference": "B"}, format="json")
    r = c.post(f"/api/v1/secteurs/{s.id}/cloturer", {"date_cloture": "2026-09-30"}, format="json")
    assert r.status_code == 400 and "brouillon" in str(r.data)


def test_reouverture_exige_motif_et_recule_seulement(ctx):
    s, g, _ = ctx
    c = _c(g)
    c.post(f"/api/v1/secteurs/{s.id}/cloturer", {"date_cloture": "2026-09-30"}, format="json")
    assert c.post(f"/api/v1/secteurs/{s.id}/rouvrir-periode",
                  {"nouvelle_date_cloture": "2026-08-31"}, format="json").status_code == 400  # motif manquant
    assert c.post(f"/api/v1/secteurs/{s.id}/rouvrir-periode",
                  {"nouvelle_date_cloture": "2026-10-15", "motif": "avance"}, format="json").status_code == 400
    ok = c.post(f"/api/v1/secteurs/{s.id}/rouvrir-periode",
                {"nouvelle_date_cloture": "2026-08-31", "motif": "régularisation d'août"}, format="json")
    assert ok.status_code == 200 and ok.data["date_cloture"] == "2026-08-31"
    full = c.post(f"/api/v1/secteurs/{s.id}/rouvrir-periode",
                  {"nouvelle_date_cloture": None, "motif": "réouverture complète"}, format="json")
    assert full.data["date_cloture"] is None
    assert JournalAudit.objects.filter(action="reouverture_periode").count() == 2


def test_secteur_hors_perimetre_donne_404(ctx):
    s, g, _ = ctx
    autre = Secteur.objects.create(code="autre", nom="Autre")
    assert _c(g).post(f"/api/v1/secteurs/{autre.id}/cloturer", {"date_cloture": "2026-09-30"}, format="json").status_code == 404


def test_jour_local_bascule_a_minuit_brazzaville():
    # 23h30 UTC le 30/09 = 00h30 le 1er/10 à Brazzaville (UTC+1)
    dt = datetime.datetime(2026, 9, 30, 23, 30, tzinfo=datetime.timezone.utc)
    assert jour_local(dt) == datetime.date(2026, 10, 1)
    assert jour_local(datetime.date(2026, 9, 30)) == datetime.date(2026, 9, 30)


def test_periode_close_utilise_le_jour_local(db):
    s = Secteur.objects.create(code="z", nom="Z", date_cloture=datetime.date(2026, 9, 30))
    avant_minuit_local = datetime.datetime(2026, 9, 30, 22, 30, tzinfo=datetime.timezone.utc)   # 23h30 locale : close
    apres_minuit_local = datetime.datetime(2026, 9, 30, 23, 30, tzinfo=datetime.timezone.utc)   # 00h30 locale : ouvert
    assert workflow.periode_close(s, avant_minuit_local) is True
    assert workflow.periode_close(s, apres_minuit_local) is False
