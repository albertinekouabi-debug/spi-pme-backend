import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from django.core.cache import cache


RACINE = Path(__file__).resolve().parents[3]


@pytest.mark.redis_process
def test_huit_echecs_de_connexion_sont_partages_entre_processus():
    if os.environ.get("SPI_PME_TEST_REDIS") != "1":
        pytest.skip("Redis de test non configuré; aucun cache local ne simule cette garantie.")

    identifiant = f"redis-processus-{uuid.uuid4().hex}"
    cache_key = f"verrou-connexion:{identifiant}"
    cache.delete(cache_key)
    environnement = os.environ.copy()
    environnement["DJANGO_SETTINGS_MODULE"] = "spi_pme.settings_test"
    script = (
        "from apps.accounts.verrouillage import enregistrer_echec; "
        f"enregistrer_echec({identifiant!r})"
    )
    processus = [
        subprocess.Popen(
            [sys.executable, "-c", script],
            cwd=RACINE,
            env=environnement,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(8)
    ]

    sorties = [processus_i.communicate(timeout=30) for processus_i in processus]

    assert all(processus_i.returncode == 0 for processus_i in processus), sorties
    assert cache.get(cache_key) == 8
    cache.delete(cache_key)
