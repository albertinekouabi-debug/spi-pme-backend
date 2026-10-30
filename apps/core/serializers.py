from rest_framework import serializers

from .models import Secteur


class SecteurSerializer(serializers.ModelSerializer):
    class Meta:
        model = Secteur
        fields = ["id", "code", "nom", "date_cloture"]  # date_cloture : dernier jour clôturé (null = aucune clôture)
        read_only_fields = fields


class CloturePeriodeSerializer(serializers.Serializer):
    date_cloture = serializers.DateField()


class ReouverturePeriodeSerializer(serializers.Serializer):
    nouvelle_date_cloture = serializers.DateField(allow_null=True)  # null = réouverture complète
    motif = serializers.CharField(min_length=5, max_length=500)

