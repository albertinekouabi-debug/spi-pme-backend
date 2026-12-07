from django.db import migrations, models


def renseigner_empreintes_historiques(apps, schema_editor):
    ImportFichier = apps.get_model("imports", "ImportFichier")
    for pk in ImportFichier.objects.filter(empreinte="").values_list("pk", flat=True).iterator():
        ImportFichier.objects.filter(pk=pk).update(empreinte=f"legacy-{pk:056d}")


class Migration(migrations.Migration):

    dependencies = [
        ("imports", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="importfichier",
            name="empreinte",
            field=models.CharField(blank=True, default="", max_length=64),
            preserve_default=False,
        ),
        migrations.RunPython(renseigner_empreintes_historiques, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="importfichier",
            name="empreinte",
            field=models.CharField(max_length=64),
        ),
        migrations.AddConstraint(
            model_name="importfichier",
            constraint=models.UniqueConstraint(
                fields=("secteur", "empreinte"),
                name="uniq_import_secteur_empreinte",
            ),
        ),
    ]
