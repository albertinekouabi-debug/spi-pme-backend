from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory, SimpleTestCase

from apps.treasury.admin import FactureAdmin, TransactionAdmin
from apps.treasury.models import Facture, Transaction


class TestAdminFinancierLectureSeule(SimpleTestCase):
    def test_transactions_et_factures_ne_sont_pas_modifiables_dans_admin(self):
        requete = RequestFactory().get("/admin/")
        administrateurs = (
            TransactionAdmin(Transaction, AdminSite()),
            FactureAdmin(Facture, AdminSite()),
        )

        for administrateur in administrateurs:
            with self.subTest(model=administrateur.model.__name__):
                assert administrateur.has_add_permission(requete) is False
                assert administrateur.has_change_permission(requete) is False
                assert administrateur.has_delete_permission(requete) is False
