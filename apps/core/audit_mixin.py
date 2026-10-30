"""
Journalisation systématique des créations / modifications / suppressions via l'API (audit du 25/10/2026, N4/N5).

Avant ce mixin, seuls le workflow financier, l'authentification, la conformité, les imports, etc. écrivaient dans
le journal : créer, modifier ou supprimer une transaction, une facture, une entité, une ressource ou une tâche
ne laissait aucune trace. Un viewset déclare simplement :

    class XViewSet(AuditeCrudMixin, ..., viewsets.ModelViewSet):
        audit_module = "treasury"
        audit_nom = "transaction"
        audit_champs = ("type", "montant", ...)   # liste blanche : jamais de données de contact ni de secrets

Actions journalisées : creation_<nom>, modification_<nom> (diff champ par champ), suppression_<nom>,
suppression_refusee_<nom> (résultat « echec », lorsque l'intégrité référentielle bloque la suppression).
"""
import datetime
import decimal

from django.db.models import Model, ProtectedError
from rest_framework.throttling import BaseThrottle


def _jsonable(valeur):
    if isinstance(valeur, Model):
        return valeur.pk
    if isinstance(valeur, decimal.Decimal):
        return str(valeur)
    if isinstance(valeur, (datetime.datetime, datetime.date)):
        return valeur.isoformat()
    if isinstance(valeur, (str, int, float, bool)) or valeur is None:
        return valeur
    return str(valeur)


class AuditeCrudMixin:
    audit_module: str = ""
    audit_nom: str = ""
    audit_champs: tuple = ()

    # -- outils ----------------------------------------------------------------------------------
    def _audit_resume(self, instance) -> dict:
        return {champ: _jsonable(getattr(instance, champ, None)) for champ in self.audit_champs}

    def _audit(self, action, instance=None, *, cible_id=None, details=None, resultat="reussi"):
        from apps.audit.services import enregistrer  # import différé : audit ne dépend de rien d'autre

        enregistrer(
            action=f"{action}_{self.audit_nom}",
            module=self.audit_module,
            resultat=resultat,
            auteur=self.request.user if self.request.user.is_authenticated else None,
            cible=instance if cible_id is None else None,
            cible_type=instance.__class__.__name__ if (instance is not None and cible_id is not None) else None,
            cible_id=cible_id,
            details=details,
            adresse_ip=BaseThrottle().get_ident(self.request),
        )

    # -- points d'extension DRF --------------------------------------------------------------------
    def perform_create(self, serializer):
        super().perform_create(serializer)
        self._audit("creation", serializer.instance, details={"apres": self._audit_resume(serializer.instance)})

    def perform_update(self, serializer):
        avant = self._audit_resume(serializer.instance)
        super().perform_update(serializer)
        apres = self._audit_resume(serializer.instance)
        diff = {champ: [avant[champ], apres[champ]] for champ in avant if avant[champ] != apres[champ]}
        self._audit("modification", serializer.instance, details={"modifications": diff})

    def perform_destroy(self, instance):
        resume, pk = self._audit_resume(instance), instance.pk  # après delete(), instance.pk vaut None
        try:
            super().perform_destroy(instance)
        except ProtectedError:
            self._audit("suppression_refusee", instance, cible_id=str(pk), resultat="echec",
                        details={"supprime": resume})
            raise
        self._audit("suppression", instance, cible_id=str(pk), details={"supprime": resume})
