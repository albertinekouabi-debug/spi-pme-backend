"""S4 (audit du 25/10/2026) : une méthode HTTP absente de `required_permissions` ne doit plus ouvrir l'accès."""
import pytest
from django.core.management import call_command
from rest_framework.test import APIRequestFactory

from apps.accounts.models import Role, Utilisateur
from apps.accounts.permissions import HasRolePermission
from apps.core.models import Secteur


class VueAvecDelete:
    required_permissions = {"GET": ["audit.read"]}

    def delete(self):  # gestionnaire existant mais NON déclaré dans required_permissions
        ...


class VueSansDelete:
    required_permissions = {"GET": ["audit.read"]}


@pytest.fixture
def auditeur(db):
    call_command("seed_rbac")
    s = Secteur.objects.get(code="commerce")
    return Utilisateur.objects.create_user(email="a@x.com", nom_utilisateur="a", password="MotDePasse#2026",
                                           role=Role.objects.get(nom="Auditeur"), secteur_principal=s)


def _req(methode, user):
    r = getattr(APIRequestFactory(), methode)("/")
    r.user = user
    return r


def test_methode_non_declaree_avec_gestionnaire_est_refusee(auditeur):
    assert HasRolePermission().has_permission(_req("delete", auditeur), VueAvecDelete()) is False


def test_methode_sans_gestionnaire_laisse_passer_pour_un_405(auditeur):
    assert HasRolePermission().has_permission(_req("delete", auditeur), VueSansDelete()) is True


def test_methode_retiree_par_http_method_names_laisse_passer_pour_un_405(auditeur):
    class VueSansSuppression:
        required_permissions = {"GET": ["audit.read"]}
        http_method_names = ["get", "post", "head", "options"]
        def delete(self): ...  # attaché par DRF même si la méthode est exclue

    assert HasRolePermission().has_permission(_req("delete", auditeur), VueSansSuppression()) is True


def test_head_et_options_suivent_les_droits_de_get(auditeur):
    class VueLecture:
        required_permissions = {"GET": ["treasury.close"]}  # permission que l'Auditeur n'a pas
        def options(self): ...
        def head(self): ...
    assert HasRolePermission().has_permission(_req("options", auditeur), VueLecture()) is False
    assert HasRolePermission().has_permission(_req("head", auditeur), VueLecture()) is False


def test_methode_declaree_inchangee(auditeur):
    assert HasRolePermission().has_permission(_req("get", auditeur), VueAvecDelete()) is True


def test_mapping_default_toujours_respecte(auditeur):
    class VueDefault:
        required_permissions = {"DEFAULT": ["audit.read"]}
        def delete(self): ...
    assert HasRolePermission().has_permission(_req("delete", auditeur), VueDefault()) is True
