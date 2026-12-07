"""
Service métier : clôture de période comptable d'un secteur.

Source UNIQUE de la règle, utilisée par l'API (`CloturerPeriodeView`) ET par l'assistant (action contrôlée `cloturer_periode`) :
aucune des deux voies ne peut contourner les garde-fous. `controler_cloture` valide sans rien écrire (simulation) ; `cloturer_periode`
écrit. À appeler dans une transaction, le secteur étant verrouillé (select_for_update).
"""
import datetime

from rest_framework.exceptions import ValidationError

from .fuseau import aujourdhui_local, debut_du_jour


def controler_cloture(secteur, nouvelle):
    from apps.treasury.models import Transaction

    if nouvelle > aujourdhui_local():
        raise ValidationError({"date_cloture": "On ne peut pas clôturer une période future."})
    if secteur.date_cloture and nouvelle <= secteur.date_cloture:
        raise ValidationError({"date_cloture": (
            f"La période est déjà clôturée jusqu'au {secteur.date_cloture:%d/%m/%Y} : utiliser /rouvrir-periode pour reculer la clôture.")})
    brouillons = Transaction.objects.filter(
        secteur=secteur, statut="brouillon", date_transaction__lt=debut_du_jour(nouvelle + datetime.timedelta(days=1))).count()
    if brouillons:
        raise ValidationError({"date_cloture": (
            f"{brouillons} brouillon(s) datés jusqu'au {nouvelle:%d/%m/%Y} : les valider ou les supprimer avant de clôturer.")})


def cloturer_periode(secteur, nouvelle, utilisateur, adresse_ip=None, origine="utilisateur", complement=None):
    from apps.audit.services import enregistrer

    controler_cloture(secteur, nouvelle)
    ancienne = secteur.date_cloture
    secteur.date_cloture = nouvelle
    secteur.save(update_fields=["date_cloture"])
    details = {"ancienne_date_cloture": ancienne.isoformat() if ancienne else None, "nouvelle_date_cloture": nouvelle.isoformat(),
               "motif": None, "origine": origine}
    details.update(complement or {})
    enregistrer(action="cloture_periode", module="treasury", auteur=utilisateur, cible=secteur, details=details, adresse_ip=adresse_ip)
    return secteur
