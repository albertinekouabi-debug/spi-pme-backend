"""
Convertit le CODE de devise de données existantes (ex. XOF -> XAF) : SIMULATION par défaut.

    python manage.py migrer_devise --de XOF --vers XAF              # affiche seulement ce qui serait modifié
    python manage.py migrer_devise --de XOF --vers XAF --appliquer  # applique (journalisé)

Seul le code change : les montants ne sont PAS convertis (XOF et XAF sont à parité 1:1, même arrimage à l'euro).
L'immutabilité des transactions validées est contournée volontairement ici, une seule fois, et tracée dans le journal.
"""
from django.core.management.base import BaseCommand
from django.db import transaction as db_transaction

from apps.audit.services import enregistrer
from apps.core.models import ParametreSysteme
from apps.treasury.models import Transaction


class Command(BaseCommand):
    help = "Remplace le code de devise de transactions et de paramètres existants (simulation par défaut)."

    def add_arguments(self, parser):
        parser.add_argument("--de", required=True)
        parser.add_argument("--vers", required=True)
        parser.add_argument("--appliquer", action="store_true", help="Applique réellement les changements.")

    def handle(self, *args, de, vers, appliquer, **options):
        de, vers = de.upper(), vers.upper()
        transactions = Transaction.objects.filter(devise=de)
        parametres = [p for p in ParametreSysteme.objects.all() if isinstance(p.valeur, dict) and p.valeur.get("devise") == de]
        self.stdout.write(f"{transactions.count()} transaction(s) en {de} ; {len(parametres)} paramètre(s) système en {de}.")
        if not appliquer:
            self.stdout.write(self.style.WARNING("Simulation : aucune modification. Relancer avec --appliquer pour confirmer."))
            return
        with db_transaction.atomic():
            n = transactions.update(devise=vers)  # update() : volontairement hors save() (immutabilité), journalisé ci-dessous
            for p in parametres:
                p.valeur = {**p.valeur, "devise": vers}
                p.save(update_fields=["valeur"])
            enregistrer(action="migration_devise", module="treasury",
                        details={"de": de, "vers": vers, "transactions": n, "parametres": len(parametres)})
        self.stdout.write(self.style.SUCCESS(f"{n} transaction(s) et {len(parametres)} paramètre(s) convertis {de} -> {vers}."))
