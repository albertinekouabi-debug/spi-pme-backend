import datetime

from django.db import transaction as db_transaction
from django.http import Http404
from rest_framework import generics, permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasRolePermission

from .fuseau import aujourdhui_local, debut_du_jour
from . import periodes, profils_sectoriels as profils
from .models import ConfigurationSectorielle, Secteur
from .perimetre import secteurs_autorises
from .serializers import CloturePeriodeSerializer, ReouverturePeriodeSerializer, SecteurSerializer


class MesSecteursView(generics.ListAPIView):
    """
    GET /api/v1/secteurs — secteurs accessibles à l'utilisateur connecté
    (secteur_principal + secteurs secondaires), utilisé pour peupler le
    sélecteur "Secteur actif". Ne retourne JAMAIS tous les secteurs du
    système ici — c'est un endpoint utilisateur, pas un outil de gestion.
    Le CRUD des secteurs eux-mêmes (Administration) est un chantier séparé,
    non couvert par cet endpoint.
    """

    serializer_class = SecteurSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        ids_accessibles = set(user.secteurs.values_list("id", flat=True))
        if user.secteur_principal_id:
            ids_accessibles.add(user.secteur_principal_id)
        return Secteur.objects.filter(id__in=ids_accessibles, actif=True).order_by("nom")


class _PeriodeSecteurBase(APIView):
    """
    Clôture comptable d'un secteur (audit du 25/10/2026, N6). `Secteur.date_cloture` est le DERNIER jour clôturé :
    le workflow financier (treasury/workflow.py) refuse toute écriture datée dans ou avant cette date.
    Jusqu'ici la permission `treasury.close` existait et le garde-fou aussi, mais aucune API ne permettait de
    clôturer ou de rouvrir une période.
    """

    permission_classes = [HasRolePermission]
    required_permissions = {"POST": ["treasury.close"]}

    def _secteur(self, request, pk, *, verrouiller=False):
        ids = secteurs_autorises(request.user)
        if ids is not None and pk not in ids:
            raise Http404  # on ne révèle pas l'existence d'un secteur hors périmètre
        secteurs = Secteur.objects.filter(pk=pk, actif=True)
        if verrouiller:
            secteurs = secteurs.select_for_update()
        try:
            return secteurs.get()
        except Secteur.DoesNotExist:
            raise Http404

    @staticmethod
    def _journaliser(action, request, secteur, ancienne, nouvelle, motif=None):
        from apps.audit.services import enregistrer
        from rest_framework.throttling import BaseThrottle

        enregistrer(
            action=action, module="treasury", auteur=request.user, cible=secteur,
            details={"ancienne_date_cloture": ancienne.isoformat() if ancienne else None,
                     "nouvelle_date_cloture": nouvelle.isoformat() if nouvelle else None, "motif": motif},
            adresse_ip=BaseThrottle().get_ident(request),
        )


class CloturerPeriodeView(_PeriodeSecteurBase):
    """POST /api/v1/secteurs/{id}/cloturer {"date_cloture": "AAAA-MM-JJ"} — avance la clôture (jamais en arrière)."""

    def post(self, request, pk):
        serializer = CloturePeriodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        nouvelle = serializer.validated_data["date_cloture"]

        from rest_framework.throttling import BaseThrottle

        with db_transaction.atomic():
            secteur = self._secteur(request, pk, verrouiller=True)
            periodes.cloturer_periode(secteur, nouvelle, request.user, BaseThrottle().get_ident(request))
        return Response(SecteurSerializer(secteur).data, status=status.HTTP_200_OK)


class RouvrirPeriodeView(_PeriodeSecteurBase):
    """POST /api/v1/secteurs/{id}/rouvrir-periode {"nouvelle_date_cloture": date|null, "motif": "..."} — recule la clôture."""

    def post(self, request, pk):
        serializer = ReouverturePeriodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        nouvelle = serializer.validated_data["nouvelle_date_cloture"]
        motif = serializer.validated_data["motif"]

        with db_transaction.atomic():
            secteur = self._secteur(request, pk, verrouiller=True)
            if secteur.date_cloture is None:
                raise ValidationError({"nouvelle_date_cloture": "Aucune période n'est clôturée pour ce secteur."})
            if nouvelle is not None and nouvelle >= secteur.date_cloture:
                raise ValidationError({"nouvelle_date_cloture": (
                    f"La nouvelle date doit précéder la clôture actuelle ({secteur.date_cloture:%d/%m/%Y}).")})
            ancienne = secteur.date_cloture
            secteur.date_cloture = nouvelle
            secteur.save(update_fields=["date_cloture"])
            self._journaliser("reouverture_periode", request, secteur, ancienne, nouvelle, motif)
        return Response(SecteurSerializer(secteur).data, status=status.HTTP_200_OK)


class ProfilsSectorielsView(APIView):
    """GET profils-sectoriels : profils disponibles (assistant de configuration initiale). Aucune donnée d'entreprise."""

    def get(self, request):
        return Response([{"code": c, "libelle": p["libelle"], "modules_retires": p.get("modules_retires", [])}
                         for c, p in profils.PROFILS.items()])


class ConfigurationSecteurView(_PeriodeSecteurBase):
    """
    GET  secteurs/{id}/configuration : configuration EFFECTIVE (socle + profil + personnalisation) — tout utilisateur du secteur.
    PUT  secteurs/{id}/configuration : personnalise modules / indicateurs masqués / vocabulaire — droit `core.write`, journalisé.
    """

    required_permissions = {"GET": [], "PUT": ["core.write"]}

    def get(self, request, pk):
        secteur = self._secteur(request, pk)
        return Response(profils.configuration_effective(secteur))

    def put(self, request, pk):
        if not isinstance(request.data, dict):
            raise ValidationError({"detail": "objet JSON attendu."})
        try:
            modules, masques, libelles = profils.valider_personnalisation(request.data)
        except ValueError as e:
            raise ValidationError(e.args[0])
        from apps.audit.services import enregistrer
        from rest_framework.throttling import BaseThrottle

        with db_transaction.atomic():
            secteur = self._secteur(request, pk, verrouiller=True)
            ligne, _ = ConfigurationSectorielle.objects.get_or_create(secteur=secteur)
            avant = {"regles": ligne.regles, "libelles": ligne.libelles}
            regles = dict(ligne.regles or {})
            if modules is not None:
                regles["modules"] = {**regles.get("modules", {}), **modules}
            if masques is not None:
                regles["kpis_masques"] = sorted(set(masques))
            ligne.regles = regles
            if libelles is not None:
                ligne.libelles = {**(ligne.libelles or {}), **libelles}
            ligne.save()
            enregistrer(action="configuration_secteur", module="core", auteur=request.user, cible=secteur,
                        details={"avant": avant, "apres": {"regles": ligne.regles, "libelles": ligne.libelles}},
                        adresse_ip=BaseThrottle().get_ident(request))
        return Response(profils.configuration_effective(secteur))
