import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("audit", "0002_triggers_postgresql_lecture_seule"),
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="journalaudit",
            name="secteur",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="journaux_audit",
                to="core.secteur",
            ),
        ),
    ]
