"""
Point d'entrée unique pour journaliser une action sensible. Les autres
modules l'appellent via un import différé (`from apps.audit.services import
enregistrer`) pour éviter tout couplage au chargement des apps — le module
audit ne doit dépendre de rien d'autre que accounts.Utilisateur.
"""
from .models import JournalAudit


def enregistrer(action: str, module: str, resultat: str = "reussi", auteur=None, cible=None, details=None,
                adresse_ip=None, cible_type=None, cible_id=None, secteur=None) -> JournalAudit:
    """`cible_type`/`cible_id` permettent de journaliser un objet déjà supprimé (dont le pk n'existe plus)."""
    secteur_id = getattr(secteur, "pk", None)
    if secteur_id is None and cible is not None:
        secteur_id = getattr(cible, "secteur_id", None)
        if secteur_id is None and cible._meta.label_lower == "core.secteur":
            secteur_id = cible.pk
        if secteur_id is None:
            secteur_id = getattr(cible, "secteur_principal_id", None)
        if secteur_id is None and hasattr(cible, "transaction_id"):
            secteur_id = getattr(cible.transaction, "secteur_id", None)
    return JournalAudit.objects.create(
        action=action,
        module=module,
        cible_type=cible_type or (cible.__class__.__name__ if cible is not None else ""),
        cible_id=cible_id or (str(cible.pk) if cible is not None else ""),
        resultat=resultat,
        details=details or {},
        adresse_ip=adresse_ip,
        auteur=auteur,
        secteur_id=secteur_id,
    )
