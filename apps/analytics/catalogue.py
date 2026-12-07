"""
Catalogue des indicateurs (KPI) et contrôle de qualité des données — Axe 3.

Chaque indicateur a une définition, une formule, une période, une source et une règle de validation. Un indicateur dont les données
manquent n'est JAMAIS calculé « au hasard » : il est déclaré `necessite_donnees` avec ce qui manque. Les formules décrivent EXACTEMENT
les calculs de `kpi.py` / `kpis_operationnels` (un test garantit que la documentation ne peut pas diverger du code).
"""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Q
from django.utils import timezone

from apps.resources.models import Ressource
from apps.tasks.models import Tache
from apps.treasury.models import Facture, Transaction

from .kpi import FENETRE_JOURS, MIN_ELEMENTS_VARIATION, _mesure

DISPONIBLE, NECESSITE_DONNEES = "disponible", "necessite_donnees"


def _d(id_, nom, categorie, formule, unite, periode, source, regle, dispo=DISPONIBLE, manquant=None, endpoint="analytics/kpis"):
    return {"id": id_, "nom": nom, "categorie": categorie, "formule": formule, "unite": unite, "periode": periode,
            "source_donnees": source, "regle_validation": regle, "disponibilite": dispo,
            "donnees_manquantes": manquant or [], "endpoint": endpoint if dispo == DISPONIBLE else None}


FEN = f"{FENETRE_JOURS} derniers jours glissants"
DEFINITIONS = [
    _d("entrees_30j", "Recettes (30 jours)", "tresorerie", "Somme(montant) des transactions de type « entree » non brouillon.", "devise", FEN,
       "treasury.Transaction(type, montant, date_transaction, statut)", "Brouillons exclus ; contre-écritures incluses ; « information_insuffisante » si aucune transaction."),
    _d("sorties_30j", "Dépenses (30 jours)", "tresorerie", "Somme(montant) des transactions de type « sortie » non brouillon.", "devise", FEN,
       "treasury.Transaction", "Idem recettes."),
    _d("flux_net_30j", "Flux net (30 jours)", "tresorerie", "entrees_30j − sorties_30j.", "devise", FEN, "treasury.Transaction",
       "Non calculé si aucune transaction ; non fiable si plusieurs devises (voir qualité des données)."),
    _d("variation_entrees_pct", "Variation des recettes", "tresorerie", "(entrees_30j − entrees_30j_précédents) / |entrees_30j_précédents| × 100.", "%",
       "30 jours vs 30 jours précédents", "treasury.Transaction",
       f"Non calculé (null) si la base de comparaison est nulle ou si moins de {MIN_ELEMENTS_VARIATION} transactions dans l'une des deux périodes."),
    _d("variation_sorties_pct", "Variation des dépenses", "tresorerie", "Même formule que pour les recettes, sur les sorties.", "%",
       "30 jours vs 30 jours précédents", "treasury.Transaction", "Idem variation des recettes."),
    _d("solde_cumule", "Solde cumulé des flux", "tresorerie", "Somme(entrées validées) − Somme(sorties validées) depuis l'origine.", "devise", "depuis l'origine",
       "treasury.Transaction", "N'est PAS un solde bancaire (rapprochement bancaire non disponible)."),
    _d("creances_ouvertes", "Créances ouvertes", "creances", "Somme(montant net des avoirs) des factures aux statuts emise, impayee, relancee.", "devise", "instantané",
       "treasury.Facture(montant, statut, avoir_de)", "Net = montant + avoirs rattachés (montants d'avoirs négatifs)."),
    _d("creances_en_retard", "Créances en retard", "creances", "Part des créances ouvertes dont date_echeance < aujourd'hui.", "devise", "instantané",
       "treasury.Facture(date_echeance)", "Les factures sans date d'échéance ne peuvent pas être en retard : signalées par la qualité des données."),
    _d("taux_creances_en_retard_pct", "Taux de créances en retard", "creances", "creances_en_retard / creances_ouvertes × 100.", "%", "instantané",
       "treasury.Facture", "null si aucune créance ouverte."),
    _d("ressources_critiques", "Ressources critiques", "ressources", "Nombre de ressources au statut « critique ».", "nombre", "instantané",
       "resources.Ressource(statut)", "Statut recalculé à chaque mouvement ; seuils requis (voir qualité des données)."),
    _d("ressources_a_surveiller", "Ressources à surveiller", "ressources", "Nombre de ressources au statut « a_surveiller ».", "nombre", "instantané",
       "resources.Ressource(statut)", "Idem."),
    _d("taches_en_retard", "Tâches en retard", "operations", "Nombre de tâches dont echeance < aujourd'hui et statut ∈ {a_faire, en_cours}.", "nombre",
       "instantané", "tasks.Tache(echeance, statut)", "Les tâches sans échéance ne sont jamais en retard.", endpoint="analytics/kpis-operationnels"),
    _d("taux_execution_taches_30j", "Taux d'exécution des tâches", "operations",
       "Tâches terminées / (tâches terminées + à faire + en cours) parmi celles dont l'échéance tombe dans les 30 derniers jours × 100.", "%", FEN,
       "tasks.Tache(echeance, statut)", f"Tâches annulées exclues ; non calculé si moins de {MIN_ELEMENTS_VARIATION} tâches échues.", endpoint="analytics/kpis-operationnels"),
    _d("marge_brute", "Marge brute", "rentabilite", "(Ventes − Coût d'achat des marchandises vendues) / Ventes × 100.", "%", "à définir", "—",
       "Exige le coût d'achat par produit.", NECESSITE_DONNEES, ["coût d'achat unitaire des produits", "lien transaction ↔ produit vendu"]),
    _d("rotation_stock", "Rotation des stocks", "ressources", "Coût des sorties de stock de la période / valeur moyenne du stock.", "fois/période", "à définir", "—",
       "Exige la valorisation du stock.", NECESSITE_DONNEES, ["valeur unitaire des ressources renseignée", "historique des niveaux valorisé"]),
    _d("taux_atteinte_objectifs", "Taux d'atteinte des objectifs", "pilotage", "Réalisé / Objectif × 100.", "%", "par objectif", "—",
       "Exige un module Budgets & objectifs.", NECESSITE_DONNEES, ["module Budgets & objectifs"]),
]
INDEX = {d["id"]: d for d in DEFINITIONS}


def kpis_operationnels(secteur, aujourdhui):
    ouvertes = Tache.objects.filter(secteur=secteur, statut__in=["a_faire", "en_cours"])
    en_retard = ouvertes.filter(echeance__lt=aujourdhui).count()
    debut = aujourdhui - timedelta(days=FENETRE_JOURS - 1)
    echues = Tache.objects.filter(secteur=secteur, echeance__gte=debut, echeance__lte=aujourdhui).exclude(statut="annulee")
    n = echues.count()
    terminees = echues.filter(statut="terminee").count()
    taux = round(terminees / n * 100, 1) if n >= MIN_ELEMENTS_VARIATION else None
    return {
        "taches_en_retard": _mesure(Decimal(en_retard), "nombre", ouvertes.count() or 0, INDEX["taches_en_retard"]["formule"]),
        "taux_execution_taches_30j": {"valeur": taux, "unite": "%", "nb_elements": n, "definition": INDEX["taux_execution_taches_30j"]["formule"],
                                      "periode": {"debut": debut.isoformat(), "fin": aujourdhui.isoformat()},
                                      "statut": "ok" if taux is not None else "information_insuffisante"},
    }


def qualite_donnees(secteur, aujourdhui=None):
    """Contrôles de cohérence AVANT d'exploiter les indicateurs. `fiable=False` => les montants agrégés ne doivent pas être présentés comme exacts."""
    aujourdhui = aujourdhui or timezone.now().date()
    av = []

    def ajouter(code, gravite, message, nb):
        av.append({"code": code, "gravite": gravite, "message": message, "nb": nb})

    tr = Transaction.objects.filter(secteur=secteur)
    valides = tr.exclude(statut="brouillon")
    devises = sorted(set(valides.values_list("devise", flat=True)))
    if len(devises) > 1:
        ajouter("devises_multiples", "bloquant", "Plusieurs devises (" + ", ".join(devises) + ") : les totaux additionnent des montants non convertis, ils sont FAUX.", len(devises))
    anciens = tr.filter(statut="brouillon", date_creation__lt=timezone.now() - timedelta(days=7)).count()
    if anciens:
        ajouter("brouillons_anciens", "moyenne", "Brouillons de plus de 7 jours non validés : ils sont exclus des indicateurs.", anciens)
    futures = valides.filter(date_transaction__gt=timezone.now() + timedelta(days=1)).count()
    if futures:
        ajouter("transactions_futures", "elevee", "Transactions validées datées dans le futur : probable erreur de saisie de date.", futures)
    sans_echeance = Facture.objects.filter(secteur=secteur, statut__in=["emise", "impayee", "relancee"], date_echeance__isnull=True).count()
    if sans_echeance:
        ajouter("factures_sans_echeance", "moyenne", "Factures ouvertes sans date d'échéance : elles ne peuvent jamais apparaître « en retard ».", sans_echeance)
    sans_seuil = Ressource.objects.filter(secteur=secteur).filter(Q(seuil_critique__isnull=True) | Q(seuil_alerte__isnull=True)).count()
    if sans_seuil:
        ajouter("ressources_sans_seuil", "moyenne", "Ressources sans seuil critique/alerte : aucune alerte de stock possible pour elles.", sans_seuil)
    flux = valides.filter(type__in=["entree", "sortie"])
    nb_flux = flux.count()
    sans_entite = flux.filter(entite__isnull=True).count()
    if nb_flux >= MIN_ELEMENTS_VARIATION and sans_entite / nb_flux > 0.5:
        ajouter("flux_sans_entite", "faible", "Plus de la moitié des flux n'est rattachée à aucun client/fournisseur : les analyses par tiers seront pauvres.", sans_entite)
    ordre = {"bloquant": 0, "elevee": 1, "moyenne": 2, "faible": 3}
    av.sort(key=lambda a: ordre[a["gravite"]])
    return {"secteur": secteur.id, "evalue_le": aujourdhui.isoformat(), "fiable": not any(a["gravite"] == "bloquant" for a in av),
            "nb_flux_valides": nb_flux, "avertissements": av}
