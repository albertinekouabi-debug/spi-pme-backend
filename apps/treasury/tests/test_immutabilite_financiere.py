from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.core.models import Secteur
from apps.registry.models import Entite
from apps.treasury.models import Facture, Transaction


@pytest.mark.django_db
@pytest.mark.parametrize("modele", ["transaction", "facture"])
@pytest.mark.parametrize("suppression_queryset", [False, True])
def test_ecritures_financieres_ne_peuvent_pas_etre_supprimees(modele, suppression_queryset):
    secteur = Secteur.objects.create(code="commerce", nom="Commerce")
    if modele == "transaction":
        entree = Transaction.objects.create(
            type="entree",
            montant=Decimal("100.00"),
            secteur=secteur,
            date_transaction=timezone.now(),
        )
    else:
        entite = Entite.objects.create(type="client", nom="Client", secteur=secteur)
        entree = Facture.objects.create(
            numero="FACT-IMMUTABLE-1",
            entite=entite,
            montant=Decimal("100.00"),
            secteur=secteur,
        )

    with pytest.raises(ValidationError, match="ne peuvent pas être supprimées"):
        if suppression_queryset:
            type(entree).objects.filter(pk=entree.pk).delete()
        else:
            entree.delete()

    assert type(entree).objects.filter(pk=entree.pk).exists()
