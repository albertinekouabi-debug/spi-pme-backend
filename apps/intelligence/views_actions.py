"""
Points d'accès des ACTIONS CONTRÔLÉES de l'assistant : proposer → (l'humain) confirmer | annuler. Garanties : voir `actions.py`.

L'assistant utilise EXACTEMENT les mêmes endpoints et permissions que l'utilisateur connecté : aucun jeton ni droit spécial n'existe pour lui.
Rien n'est écrit avant `confirmer`.
"""
import json
from datetime import timedelta

from django.conf import settings
from django.db import transaction as db_transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, Throttled, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle
from rest_framework.views import APIView

from apps.accounts import verrouillage
from apps.accounts.permissions import HasRolePermission
from apps.audit.services import enregistrer
from apps.core.models import Secteur
from apps.core.perimetre import secteurs_autorises

from . import actions
from .models import PropositionAction

MAX_PENDANTES = 20


def _ttl():
    return timedelta(minutes=getattr(settings, "IA_ACTION_TTL_MINUTES", 30))


def _ip(request):
    return BaseThrottle().get_ident(request)


def _secteur_autorise(user, valeur):
    try:
        pk = int(valeur)
    except (TypeError, ValueError):
        raise ValidationError({"secteur": "identifiant de secteur entier attendu."})
    ids = secteurs_autorises(user)
    secteur = Secteur.objects.filter(pk=pk, actif=True).first()
    if secteur is None or (ids is not None and pk not in ids):
        raise NotFound()
    return secteur


def _serialiser(p, rejoue=False):
    d = {"id": str(p.id), "outil": p.outil, "secteur": p.secteur_id, "resume": p.resume, "sensible": p.sensible, "statut": p.statut,
         "arguments": p.arguments, "justification_non_fiable": p.justification, "cree_le": p.cree_le.isoformat(),
         "expire_le": p.expire_le.isoformat(), "resultat": p.resultat, "erreur": p.erreur,
         "confirmation_requise": p.statut == "proposee", "reauthentification_requise": bool(p.sensible and p.statut == "proposee")}
    if rejoue:
        d["rejoue"] = True
    return d


def _auditer(request, action, p, resultat="reussi", **extra):
    enregistrer(action=action, module="intelligence", resultat=resultat, auteur=request.user, cible=p, adresse_ip=_ip(request),
                details={"origine": "assistant", "outil": p.outil, "secteur": p.secteur_id, "arguments": p.arguments, **extra})


class _Base(APIView):
    permission_classes = [HasRolePermission]
    required_permissions = {"GET": ["intelligence.read"], "POST": ["intelligence.write"]}

    @staticmethod
    def _exiger(user, outil):
        if not user.a_les_permissions([outil.permission]):
            raise PermissionDenied(f"Permission requise pour cette action : {outil.permission}.")


class OutilsView(_Base):
    """GET intelligence/actions/outils : outils que CET utilisateur a le droit d'utiliser (jamais plus)."""

    def get(self, request):
        return Response([o.documentation() for o in actions.OUTILS.values() if request.user.a_les_permissions([o.permission])])


class ProposerView(_Base):
    def post(self, request):
        d = request.data
        if not isinstance(d, dict):
            raise ValidationError({"detail": "objet JSON attendu."})
        inconnus = set(d) - {"outil", "arguments", "secteur", "justification"}
        if inconnus:
            raise ValidationError({"detail": f"champs non autorisés : {sorted(inconnus)}"})
        outil = actions.OUTILS.get(d.get("outil")) if isinstance(d.get("outil"), str) else None
        if outil is None:
            raise ValidationError({"outil": "outil inconnu.", "outils": sorted(actions.OUTILS)})
        secteur = _secteur_autorise(request.user, d.get("secteur"))
        self._exiger(request.user, outil)
        args = actions.valider_arguments(outil, d.get("arguments"))
        justification = actions.nettoyer_texte(d.get("justification", ""), long=True, maximum=1000, champ="justification")
        with db_transaction.atomic():
            outil.executer(secteur, request.user, args, True)  # SIMULATION : toutes les règles métier, aucune écriture
        maintenant = timezone.now()
        if PropositionAction.objects.filter(auteur=request.user, statut="proposee", expire_le__gt=maintenant).count() >= MAX_PENDANTES:
            raise Throttled(detail=f"Trop de propositions en attente (maximum {MAX_PENDANTES}) : confirmer ou annuler les précédentes.")
        stockables = json.loads(json.dumps(args, default=str))
        p = PropositionAction.objects.create(secteur=secteur, auteur=request.user, outil=outil.nom, arguments=stockables,
                                             resume=outil.resume(args)[:500], sensible=outil.sensible, justification=justification,
                                             expire_le=maintenant + _ttl())
        _auditer(request, "proposition_action_ia", p)
        return Response(_serialiser(p), status=201)


class ListeView(_Base):
    def get(self, request):
        return Response([_serialiser(p) for p in PropositionAction.objects.filter(auteur=request.user)[:50]])


class DetailView(_Base):
    def get(self, request, pk):
        p = PropositionAction.objects.filter(pk=pk, auteur=request.user).first()
        if p is None:
            raise NotFound()
        return Response(_serialiser(p))


class ConfirmerView(_Base):
    """
    POST intelligence/actions/{id}/confirmer  {"confirmation": true[, "mot_de_passe": "..."]}
    Revérifie TOUT à la confirmation (auteur, périmètre, permission, règles métier), puis exécute dans une transaction atomique.
    Idempotent : confirmer deux fois ne réexécute jamais l'action.
    """

    def post(self, request, pk):
        d = request.data if isinstance(request.data, dict) else {}
        if set(d) - {"confirmation", "mot_de_passe"}:
            raise ValidationError({"detail": "champs non autorisés."})
        if d.get("confirmation") is not True:
            raise ValidationError({"confirmation": "confirmation explicite requise : \"confirmation\": true."})
        with db_transaction.atomic():
            p = PropositionAction.objects.select_for_update().filter(pk=pk).first()
            # IMPORTANT : un refus est RETOURNÉ (et non levé) pour que l'entrée d'audit soit validée avec la transaction ;
            # lever une exception ici annulerait l'écriture du journal et les refus ne laisseraient aucune trace.
            if p is None or p.auteur_id != request.user.id:
                if p is not None:
                    _auditer(request, "refus_action_ia", p, resultat="echec", motif="confirmation par un autre utilisateur")
                return Response({"detail": "Introuvable."}, status=404)
            if p.statut == "executee":
                return Response(_serialiser(p, rejoue=True))
            if p.statut != "proposee":
                return Response({"detail": f"Proposition {p.statut} : confirmation impossible."}, status=409)
            if p.expire_le <= timezone.now():
                p.statut = "expiree"
                p.save(update_fields=["statut"])
                return Response({"detail": "Proposition expirée : refaire la demande."}, status=409)
            outil = actions.OUTILS.get(p.outil)
            if outil is None:
                return Response({"detail": "Outil retiré."}, status=409)
            ids = secteurs_autorises(request.user)
            if ids is not None and p.secteur_id not in ids:
                _auditer(request, "refus_action_ia", p, resultat="echec", motif="secteur hors périmètre à la confirmation")
                return Response({"detail": "Ce secteur n'est plus dans votre périmètre."}, status=403)
            if not request.user.a_les_permissions([outil.permission]):
                _auditer(request, "refus_action_ia", p, resultat="echec", motif="permission retirée")
                return Response({"detail": f"Permission requise : {outil.permission}."}, status=403)
            if outil.sensible:
                cle = f"reauth:{request.user.id}"
                if verrouillage.est_verrouille(cle):
                    raise Throttled(wait=verrouillage.DUREE_VERROUILLAGE_S, detail="Trop d'échecs de réauthentification.")
                mdp = d.get("mot_de_passe")
                if not isinstance(mdp, str) or not mdp:
                    raise ValidationError({"mot_de_passe": "réauthentification requise pour une action sensible."})
                if not request.user.check_password(mdp):
                    verrouillage.enregistrer_echec(cle)
                    _auditer(request, "refus_action_ia", p, resultat="echec", motif="réauthentification échouée")
                    return Response({"detail": "Mot de passe incorrect."}, status=403)
                verrouillage.reinitialiser(cle)
            try:
                args = actions.valider_arguments(outil, p.arguments)
                with db_transaction.atomic():
                    resultat = outil.executer(p.secteur, request.user, args, False)
            except ValidationError as e:
                p.statut, p.decide_le = "echec", timezone.now()
                p.erreur = json.dumps(e.detail, ensure_ascii=False, default=str)[:2000]
                p.save(update_fields=["statut", "decide_le", "erreur"])
                _auditer(request, "echec_action_ia", p, resultat="echec", erreur=p.erreur)
                return Response({"detail": "Action refusée par les règles métier.", "erreurs": e.detail, "proposition": _serialiser(p)}, status=400)
            p.statut, p.decide_le, p.resultat = "executee", timezone.now(), resultat
            p.save(update_fields=["statut", "decide_le", "resultat"])
            _auditer(request, "execution_action_ia", p, resultat_action=resultat)
        return Response(_serialiser(p))


class AnnulerView(_Base):
    def post(self, request, pk):
        with db_transaction.atomic():
            p = PropositionAction.objects.select_for_update().filter(pk=pk, auteur=request.user).first()
            if p is None:
                raise NotFound()
            if p.statut != "proposee":
                return Response({"detail": f"Proposition {p.statut} : annulation impossible."}, status=409)
            p.statut, p.decide_le = "annulee", timezone.now()
            p.save(update_fields=["statut", "decide_le"])
            _auditer(request, "annulation_action_ia", p)
        return Response(_serialiser(p))
