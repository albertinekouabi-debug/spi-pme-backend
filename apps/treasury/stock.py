"""Opérations métier qui modifient le stock exclusivement via des transactions."""
from decimal import Decimal

from django.db import transaction as db_transaction
from django.utils import timezone

from apps.resources.models import Ressource
from apps.treasury.models import Transaction


@db_transaction.atomic
def definir_stock_importe(secteur, ressource, quantite_cible, auteur, *, import_fichier, ligne):
    ressource = Ressource.objects.select_for_update().get(pk=ressource.pk)
    if ressource.secteur_id != secteur.pk:
        raise ValueError("La ressource importée n'appartient pas au secteur cible.")
    from apps.treasury.workflow import assurer_periode_ouverte

    date_mouvement = timezone.now()
    assurer_periode_ouverte(secteur, date_mouvement)

    cible = Decimal(quantite_cible)
    avant = ressource.niveau_actuel
    variation = cible - avant
    if variation == 0:
        return None

    mouvement = Transaction.objects.create(
        type="mouvement_stock",
        quantite=variation,
        ressource=ressource,
        secteur=secteur,
        auteur=auteur,
        date_transaction=date_mouvement,
        description=f"Ajustement import #{import_fichier.pk}, ligne {ligne}"[:255],
    )

    from apps.audit.services import enregistrer

    enregistrer(
        action="ajustement_stock_import",
        module="imports",
        auteur=auteur,
        cible=mouvement,
        details={
            "import_id": import_fichier.pk,
            "ligne": ligne,
            "stock_avant": str(avant),
            "variation": str(variation),
            "stock_apres": str(cible),
        },
    )
    return mouvement


@db_transaction.atomic
def enregistrer_stock_initial(ressource, quantite, auteur):
    quantite = Decimal(quantite)
    if quantite == 0:
        return None
    ressource = Ressource.objects.select_for_update().get(pk=ressource.pk)
    return Transaction.objects.create(
        type="mouvement_stock",
        quantite=quantite,
        ressource=ressource,
        secteur_id=ressource.secteur_id,
        auteur=auteur,
        date_transaction=timezone.now(),
        description="Stock initial à la création de la ressource",
    )
