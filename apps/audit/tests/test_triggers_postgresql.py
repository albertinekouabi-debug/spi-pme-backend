"""
S5 (audit du 25/10/2026) : l'immutabilité du journal d'audit repose, en production, sur des triggers PostgreSQL
(migration 0002). Ces tests ne s'exécutent QUE sur PostgreSQL (ignorés sur SQLite) :

    # PowerShell, avec la base de test PostgreSQL configurée dans .env
    pytest apps/audit/tests/test_triggers_postgresql.py -v
"""
import pytest
from django.db import DatabaseError, connection, transaction

from apps.audit.models import JournalAudit
from apps.audit.services import enregistrer

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.skipif(connection.vendor != "postgresql", reason="triggers PL/pgSQL : PostgreSQL uniquement"),
]


def test_update_par_queryset_refuse_par_le_trigger():
    e = enregistrer(action="test_trigger", module="audit")
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            JournalAudit.objects.filter(pk=e.pk).update(resultat="echec")  # contourne save() : seul le trigger protège
    assert JournalAudit.objects.get(pk=e.pk).resultat == "reussi"


def test_delete_par_queryset_refuse_par_le_trigger():
    e = enregistrer(action="test_trigger", module="audit")
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            JournalAudit.objects.filter(pk=e.pk).delete()
    assert JournalAudit.objects.filter(pk=e.pk).exists()


def test_sql_brut_update_refuse():
    e = enregistrer(action="test_trigger", module="audit")
    with pytest.raises(DatabaseError):
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("UPDATE journal_audit SET action = 'falsifie' WHERE id = %s", [e.id])
