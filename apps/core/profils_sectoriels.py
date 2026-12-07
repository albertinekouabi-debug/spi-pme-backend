"""
Profils sectoriels — Axe 4 : un NOYAU COMMUN fiable + des différences déclarées, sans branche de code par secteur.

La configuration effective = socle ⊕ profil du secteur ⊕ personnalisation de l'entreprise (stockée dans `ConfigurationSectorielle`,
modèle existant : aucune migration). Tout ce qui n'est pas encore implémenté (alertes sectorielles, certaines visualisations, rapports,
péremption…) est marqué `disponible: False` : l'application l'affiche comme « planifié », jamais comme actif.
"""
import unicodedata

from apps.analytics.catalogue import DISPONIBLE, INDEX

MODULES = {
    "tresorerie": "Trésorerie", "registre": "Registre (clients, fournisseurs…)", "ressources": "Stocks et ressources", "taches": "Tâches",
    "factures": "Factures", "alertes": "Alertes", "analyses": "Analyses et indicateurs", "imports": "Import de données",
    "intelligence": "Assistant et suggestions", "conformite": "Conformité (espèces)",
}
SOCLE = ("tresorerie", "registre", "alertes")  # jamais désactivables : intégrité financière et traçabilité

ALERTES = {
    "stock_negatif": ("Stock négatif", True), "stock_critique": ("Stock critique", True), "stock_a_surveiller": ("Stock à surveiller", True),
    "facture_impayee": ("Facture impayée", True), "tache_en_retard": ("Tâche en retard", True), "consommation_elevee": ("Consommation élevée", True),
    "tresorerie_basse": ("Trésorerie susceptible de devenir insuffisante", False), "depense_inhabituelle": ("Dépense inhabituelle", False),
    "echeance_proche": ("Échéance proche", False), "peremption_proche": ("Produit proche de la péremption", False),
    "maintenance_due": ("Maintenance d'équipement due", False), "retard_chantier": ("Retard de chantier", False),
    "loyer_impaye": ("Loyer impayé", False), "taux_occupation_bas": ("Taux d'occupation bas", False),
}
VISUALISATIONS = {
    "courbe_flux": ("Évolution des flux (courbe)", True), "evolution_stock": ("Évolution des stocks (courbe)", True),
    "repartition": ("Répartition (secteurs)", False), "histogramme_comparatif": ("Histogramme comparatif", False),
    "pareto_depenses": ("Diagramme de Pareto des dépenses", False), "cascade_tresorerie": ("Cascade de trésorerie", False),
    "carte_chaleur_activite": ("Carte thermique d'activité", False), "comparaison_periodes": ("Comparaison de périodes", False),
}
RAPPORTS = {"synthese_mensuelle": "Synthèse mensuelle", "etat_creances": "État des créances", "etat_stock": "État des stocks",
            "export_transactions": "Export des transactions (Excel)"}

BASE = {
    "vocabulaire": {"entite": "Entité", "ressource": "Ressource", "transaction": "Transaction", "tache": "Tâche", "facture": "Facture"},
    "kpis": ["entrees_30j", "sorties_30j", "flux_net_30j", "variation_entrees_pct", "variation_sorties_pct", "solde_cumule",
             "creances_ouvertes", "creances_en_retard", "taux_creances_en_retard_pct", "ressources_critiques", "ressources_a_surveiller",
             "taches_en_retard", "taux_execution_taches_30j"],
    "alertes": ["stock_negatif", "stock_critique", "facture_impayee", "tache_en_retard", "tresorerie_basse", "depense_inhabituelle"],
    "visualisations": ["courbe_flux", "evolution_stock", "comparaison_periodes", "repartition"],
    "rapports": ["synthese_mensuelle", "etat_creances", "export_transactions"],
    "modules_retires": [], "types_ressource": ["stock", "equipement"], "particularites_stock": [],
}
_P = lambda **k: k  # noqa: E731

PROFILS = {
    "generique": _P(libelle="Entreprise générale"),
    "commerce": _P(libelle="Commerce et distribution", vocabulaire={"entite": "Client / Fournisseur", "ressource": "Article en stock"},
                   kpis=["marge_brute", "rotation_stock"], alertes=["stock_a_surveiller", "consommation_elevee"], visualisations=["pareto_depenses"],
                   rapports=["etat_stock"], particularites_stock=[("rotation", True), ("inventaire_tournant", False), ("multi_depots", False)]),
    "agriculture": _P(libelle="Agriculture et élevage", vocabulaire={"entite": "Acheteur / Fournisseur", "ressource": "Intrant / Récolte / Cheptel"},
                      types_ressource=["intrant", "recolte", "cheptel", "equipement"], kpis=["rotation_stock"], alertes=["stock_a_surveiller", "peremption_proche"],
                      visualisations=["carte_chaleur_activite"], particularites_stock=[("saisonnalite", False), ("peremption", False), ("lots", False)]),
    "industrie": _P(libelle="Industrie et production", vocabulaire={"entite": "Client / Fournisseur", "ressource": "Matière / Produit fini"},
                    types_ressource=["matiere_premiere", "produit_fini", "equipement"], kpis=["rotation_stock", "marge_brute"],
                    alertes=["stock_a_surveiller", "maintenance_due", "consommation_elevee"], visualisations=["pareto_depenses", "cascade_tresorerie"],
                    particularites_stock=[("nomenclatures", False), ("lots", False), ("maintenance", False)]),
    "transport": _P(libelle="Transport et logistique", vocabulaire={"entite": "Client / Transporteur", "ressource": "Véhicule / Pièce / Carburant"},
                    types_ressource=["vehicule", "piece", "carburant"], alertes=["maintenance_due", "consommation_elevee"], visualisations=["carte_chaleur_activite"],
                    particularites_stock=[("kilometrage", False), ("maintenance", False)]),
    "btp": _P(libelle="Bâtiment et travaux publics", vocabulaire={"entite": "Client / Sous-traitant", "ressource": "Matériau / Engin", "tache": "Lot / Tâche de chantier"},
              types_ressource=["materiau", "engin", "equipement"], alertes=["retard_chantier", "echeance_proche"], visualisations=["cascade_tresorerie", "pareto_depenses"],
              particularites_stock=[("affectation_chantier", False), ("retenues_garantie", False)]),
    "services": _P(libelle="Services et prestations", vocabulaire={"entite": "Client", "ressource": "Fourniture / Matériel"},
                   modules_retires=["ressources"], alertes=["echeance_proche"], visualisations=["histogramme_comparatif"], rapports=["synthese_mensuelle"]),
    "restauration": _P(libelle="Restauration et hôtellerie", vocabulaire={"entite": "Client / Fournisseur", "ressource": "Denrée / Consommable"},
                       types_ressource=["denree", "boisson", "equipement"], kpis=["rotation_stock"], alertes=["stock_a_surveiller", "peremption_proche", "consommation_elevee"],
                       visualisations=["carte_chaleur_activite"], particularites_stock=[("peremption", False), ("lots", False), ("pertes", False)]),
    "sante": _P(libelle="Santé", vocabulaire={"entite": "Patient / Fournisseur", "ressource": "Médicament / Consommable médical", "tache": "Soin / Tâche"},
                types_ressource=["medicament", "consommable", "equipement"], alertes=["stock_a_surveiller", "peremption_proche", "maintenance_due"],
                particularites_stock=[("peremption", False), ("lots", False), ("tracabilite", False)]),
    "education": _P(libelle="Éducation et formation", vocabulaire={"entite": "Élève / Parent / Fournisseur", "ressource": "Fourniture / Matériel pédagogique", "tache": "Activité"},
                    alertes=["facture_impayee", "echeance_proche"]),
    "immobilier": _P(libelle="Immobilier", vocabulaire={"entite": "Locataire / Propriétaire", "ressource": "Bien / Logement", "facture": "Quittance / Facture"},
                     types_ressource=["bien", "equipement"], alertes=["loyer_impaye", "taux_occupation_bas", "echeance_proche"], visualisations=["histogramme_comparatif"],
                     particularites_stock=[("taux_occupation", False), ("baux", False)]),
    "artisanat": _P(libelle="Artisanat", vocabulaire={"entite": "Client / Fournisseur", "ressource": "Matière / Outil / Création"},
                    types_ressource=["matiere_premiere", "outil", "creation"], alertes=["stock_a_surveiller"], particularites_stock=[("commandes_sur_mesure", False)]),
    "associations": _P(libelle="Associations et organisations", vocabulaire={"entite": "Membre / Donateur / Fournisseur", "transaction": "Cotisation / Don / Dépense"},
                       modules_retires=["factures"], alertes=["echeance_proche"], visualisations=["repartition"], rapports=["synthese_mensuelle"]),
    "finance": _P(libelle="Finance et microfinance", vocabulaire={"entite": "Client / Emprunteur", "ressource": "Actif"}, modules_retires=["ressources"],
                  alertes=["facture_impayee", "echeance_proche"], visualisations=["cascade_tresorerie"]),
    "marketing": _P(libelle="Marketing et communication", vocabulaire={"entite": "Client / Prestataire", "ressource": "Support / Matériel", "tache": "Campagne / Tâche"},
                    modules_retires=["ressources"], visualisations=["histogramme_comparatif"]),
    "tech": _P(libelle="Technologie et développement", vocabulaire={"entite": "Client / Prestataire", "ressource": "Équipement / Licence", "tache": "Ticket / Tâche"},
               modules_retires=["ressources"], visualisations=["histogramme_comparatif"]),
}


def _profil(code):
    return PROFILS.get(code) or PROFILS["generique"]


def _liste(cle, profil):
    vus, res = set(), []
    for x in BASE.get(cle, []) + list(profil.get(cle, [])):
        if x not in vus:
            vus.add(x)
            res.append(x)
    return res


def configuration_effective(secteur):
    code = secteur.code
    p = _profil(code)
    try:
        ligne = secteur.configuration
    except Exception:
        ligne = None
    regles = (ligne.regles if ligne else {}) or {}
    perso = regles.get("modules", {})
    modules = {}
    for m, lib in MODULES.items():
        actif = m not in p.get("modules_retires", [])
        if m not in SOCLE and m in perso:
            actif = bool(perso[m])
        modules[m] = {"libelle": lib, "actif": True if m in SOCLE else actif, "socle": m in SOCLE}
    masques = [k for k in regles.get("kpis_masques", []) if k in INDEX]
    ids = _liste("kpis", p)
    if not modules["ressources"]["actif"]:
        ids = [k for k in ids if INDEX[k]["categorie"] != "ressources"]
    return {
        "secteur": {"id": secteur.id, "code": code, "nom": secteur.nom},
        "profil": {"code": code if code in PROFILS else "generique", "libelle": p["libelle"]},
        "modules": modules,
        "kpis_actifs": [k for k in ids if k not in masques and INDEX[k]["disponibilite"] == DISPONIBLE],
        "kpis_planifies": [{"id": k, "donnees_manquantes": INDEX[k]["donnees_manquantes"]} for k in ids if INDEX[k]["disponibilite"] != DISPONIBLE],
        "kpis_masques": masques,
        "vocabulaire": {**BASE["vocabulaire"], **p.get("vocabulaire", {}), **((ligne.libelles if ligne else {}) or {})},
        "types_ressource": p.get("types_ressource", BASE["types_ressource"]),
        "particularites_stock": [{"id": i, "disponible": d} for i, d in p.get("particularites_stock", [])],
        "alertes": [{"id": a, "libelle": ALERTES[a][0], "disponible": ALERTES[a][1]} for a in _liste("alertes", p)],
        "visualisations": [{"id": v, "libelle": VISUALISATIONS[v][0], "disponible": VISUALISATIONS[v][1]} for v in _liste("visualisations", p)],
        "rapports": [{"id": r, "libelle": RAPPORTS[r], "disponible": False} for r in _liste("rapports", p)],
        "personnalise": bool(regles or (ligne and ligne.libelles)),
    }


CLES_VOCABULAIRE = tuple(BASE["vocabulaire"])


def nettoyer_libelle(v):
    v = unicodedata.normalize("NFC", str(v)).strip()
    if any(unicodedata.category(c).startswith("C") for c in v) or not 2 <= len(v) <= 40:
        raise ValueError("2 à 40 caractères, sans caractères de contrôle.")
    return v


def valider_personnalisation(donnees):
    """Valide le corps d'un PUT. Retourne (modules, kpis_masques, libelles) ou lève ValueError avec un message par champ."""
    inconnues = set(donnees) - {"modules", "kpis_masques", "libelles"}
    if inconnues:
        raise ValueError({"champs_inconnus": sorted(inconnues)})
    modules, masques, libelles = donnees.get("modules"), donnees.get("kpis_masques"), donnees.get("libelles")
    if modules is not None:
        if not isinstance(modules, dict) or any(not isinstance(v, bool) for v in modules.values()):
            raise ValueError({"modules": "objet {module: true|false} attendu."})
        for m, v in modules.items():
            if m not in MODULES:
                raise ValueError({"modules": f"module inconnu : {m}"})
            if m in SOCLE and v is False:
                raise ValueError({"modules": f"« {MODULES[m]} » fait partie du socle et ne peut pas être désactivé."})
    if masques is not None:
        if not isinstance(masques, list) or len(masques) > 50 or any(k not in INDEX for k in masques):
            raise ValueError({"kpis_masques": "liste d'identifiants d'indicateurs du catalogue attendue."})
    if libelles is not None:
        if not isinstance(libelles, dict) or any(k not in CLES_VOCABULAIRE for k in libelles):
            raise ValueError({"libelles": f"clés autorisées : {', '.join(CLES_VOCABULAIRE)}."})
        try:
            libelles = {k: nettoyer_libelle(v) for k, v in libelles.items()}
        except ValueError as e:
            raise ValueError({"libelles": str(e)})
    return modules, masques, libelles
