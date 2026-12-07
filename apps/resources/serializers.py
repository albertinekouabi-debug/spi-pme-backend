from rest_framework import serializers
from django.db import transaction as db_transaction

from apps.core.perimetre import verifier_perimetre

from .models import Ressource


class RessourceSerializer(serializers.ModelSerializer):
    secteur_nom = serializers.CharField(source="secteur.nom", read_only=True)
    entite_nom = serializers.CharField(source="entite.nom", read_only=True, default=None)
    statut = serializers.CharField(read_only=True)  # FR-STK-02 : calculé, jamais saisi

    class Meta:
        model = Ressource
        fields = [
            "version",
            "id", "type", "nom", "unite", "valeur_unitaire", "niveau_actuel", "seuil_critique", "seuil_alerte",
            "statut", "emplacement", "entite", "entite_nom", "secteur", "secteur_nom",
            "cree_par", "date_creation", "date_maj",
        ]
        read_only_fields = ["id", "version", "statut", "cree_par", "date_creation", "date_maj"]

    def validate(self, attrs):
        if self.instance is not None and "niveau_actuel" in self.initial_data:
            raise serializers.ValidationError(
                {"niveau_actuel": "Le stock se modifie uniquement par un mouvement de stock."}
            )
        verifier_perimetre(self, attrs, liens=("entite",))
        seuil_critique = attrs.get("seuil_critique", getattr(self.instance, "seuil_critique", None))
        seuil_alerte = attrs.get("seuil_alerte", getattr(self.instance, "seuil_alerte", None))
        if seuil_critique is not None and seuil_alerte is not None and seuil_critique > seuil_alerte:
            raise serializers.ValidationError(
                {"seuil_critique": "Le seuil critique doit être inférieur ou égal au seuil d'alerte."}
            )
        return attrs

    @db_transaction.atomic
    def create(self, validated_data):
        request = self.context.get("request")
        niveau_initial = validated_data.pop("niveau_actuel", 0)
        validated_data["niveau_actuel"] = 0
        if request and request.user.is_authenticated:
            validated_data["cree_par"] = request.user
        ressource = super().create(validated_data)
        from apps.treasury.stock import enregistrer_stock_initial

        enregistrer_stock_initial(
            ressource,
            niveau_initial,
            request.user if request and request.user.is_authenticated else None,
        )
        return ressource
