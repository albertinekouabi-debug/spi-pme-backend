"""
Devise de l'application (audit du 25/10/2026, M1). Le produit cible la zone CEMAC/COBAC (Congo-Brazzaville) : sa
monnaie est le franc CFA de l'Afrique centrale, code ISO 4217 `XAF`. Le code `XOF` désigne le franc CFA de l'Afrique
de l'Ouest (UEMOA/BCEAO) : l'utiliser ici faussait les KPI, les messages du copilote et le paramétrage de conformité.
Valeur unique, modifiable par réglage : settings.DEVISE_PAR_DEFAUT (variable d'environnement DJANGO_DEVISE).
"""
from django.conf import settings


def devise_par_defaut() -> str:
    return getattr(settings, "DEVISE_PAR_DEFAUT", "XAF")
