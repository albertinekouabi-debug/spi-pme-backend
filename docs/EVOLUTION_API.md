# SPI-PME — Évolutions du backend (Axes 3, 4, 5.5 et 6)

Ce document décrit ce qui a été ajouté : API, migration, règles de sécurité, décisions restant à prendre. Tout est couvert par des tests
(`apps/analytics/tests/test_catalogue_kpi.py`, `apps/core/tests/test_profils_sectoriels.py`, `apps/intelligence/tests/test_actions_assistant.py`).

## 1. Catalogue des indicateurs et qualité des données

| Méthode | URL | Permission | Rôle |
|---|---|---|---|
| GET | `/api/v1/analytics/catalogue` | `analytics.read` | 16 indicateurs : id, nom, catégorie, **formule**, unité, **période**, **source**, **règle de validation**, disponibilité |
| GET | `/api/v1/analytics/kpis-operationnels?secteur=` | `analytics.read` | `taches_en_retard`, `taux_execution_taches_30j` |
| GET | `/api/v1/analytics/qualite?secteur=` | `analytics.read` | `fiable` + avertissements (devises multiples = **bloquant**, brouillons anciens, factures sans échéance, ressources sans seuil…) |

* Un indicateur dont les données manquent (marge brute, rotation des stocks, objectifs) est `necessite_donnees` avec `donnees_manquantes` : il n'est
  **jamais** calculé ni simulé.
* Si `fiable = false`, l'interface ne doit pas présenter les totaux comme exacts.
* Un test garantit que tout indicateur calculé par le code figure au catalogue (la documentation ne peut pas diverger).

## 2. Configuration sectorielle (noyau commun + profils)

| Méthode | URL | Permission |
|---|---|---|
| GET | `/api/v1/profils-sectoriels` | authentifié |
| GET | `/api/v1/secteurs/{id}/configuration` | authentifié, secteur dans le périmètre |
| PUT | `/api/v1/secteurs/{id}/configuration` | `core.write` (Administrateur) ; journalisé (`configuration_secteur`) |

* 15 profils (11 secteurs existants + `btp`, `industrie`, `services`, `associations`, ajoutés au seed `seed_rbac`).
* Configuration effective = socle ⊕ profil ⊕ personnalisation (`ConfigurationSectorielle.regles/libelles`, modèle existant : **aucune migration**).
* Corps du PUT (validation stricte, aucune écriture partielle) : `{"modules": {"taches": false}, "kpis_masques": ["solde_cumule"], "libelles": {"entite": "Abonné"}}`.
* Le **socle** (trésorerie, registre, alertes) ne peut pas être désactivé (intégrité financière et traçabilité).
* Tout ce qui n'est pas encore implémenté est `disponible: false` (« planifié ») : alertes sectorielles, visualisations, rapports, péremption…

## 3. Actions contrôlées de l'assistant

L'assistant **ne modifie jamais la base**. Il crée des *propositions* (données inertes) ; l'exécution n'a lieu que si l'**humain confirme**.

| Méthode | URL | Rôle |
|---|---|---|
| GET | `/api/v1/intelligence/actions/outils` | outils autorisés pour CET utilisateur |
| POST | `/api/v1/intelligence/actions/proposer` | `{outil, arguments, secteur, justification?}` → 201, rien n'est écrit |
| POST | `/api/v1/intelligence/actions/{id}/confirmer` | `{"confirmation": true[, "mot_de_passe": "…"]}` |
| POST | `/api/v1/intelligence/actions/{id}/annuler` | annule une proposition en attente |
| GET | `/api/v1/intelligence/actions` · `/{id}` | historique personnel |

Outils (liste blanche fermée) :

| Outil | Permission | Sensible | Effet |
|---|---|---|---|
| `creer_tache` | `tasks.write` | non | crée une tâche « à faire » |
| `preparer_transaction` | `treasury.write` | non | crée un **BROUILLON** (jamais validé : la validation reste humaine) |
| `cloturer_periode` | `treasury.close` | **oui** → mot de passe exigé | clôture via le service partagé `core.periodes` |

Garanties testées : outil inconnu refusé ; clés d'arguments inconnues refusées (impossible de forcer `statut="validee"`) ; types, bornes, Unicode,
caractères de contrôle ; `justification` = donnée non fiable jamais interprétée ; permissions de l'utilisateur **revérifiées à la confirmation** ;
seul l'auteur peut confirmer ; confirmation idempotente ; expiration (30 min, `IA_ACTION_TTL_MINUTES`) ; plafond de 20 propositions en attente ;
verrouillage après 8 échecs de réauthentification ; règles métier revérifiées (un échec est persisté, pas rejoué) ; **refus journalisés**
(`refus_action_ia`), exécutions (`execution_action_ia`, `origine = assistant`) ; aucun accès SQL direct dans le registre (test statique).

## 4. Migrations
* `intelligence/0002_proposition_action` : crée `PropositionAction` (additive, non destructive). Sauvegarder la base avant `migrate` reste recommandé.

## 5. Décisions à prendre (non bloquantes)
1. Étendre `core.write` au rôle Gérant (aujourd'hui : Administrateur seulement) pour la configuration sectorielle.
2. Donner l'accès à l'assistant (`intelligence.read/write`) au rôle Employé (aujourd'hui : aucun accès).
3. Outils supplémentaires de l'assistant (ex. `generer_rapport`) : à ajouter après la création du moteur de rapports.
