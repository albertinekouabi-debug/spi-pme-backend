# Plan de corrections sécurité — SPI-PME

## Principes

- Aucune base réelle, aucun secret et aucune sauvegarde n'ont été utilisés.
- Les changements locaux existants sont préservés; aucun commit ni push.
- Le stock négatif autorisé reste possible et continue de déclencher la logique d'alerte existante.
- Les écritures financières restent append-only; facture et transaction sont corrigées par les workflows existants, pas supprimées.

## Plan priorisé

| Priorité | Sujet / action | État du code | Validation requise |
|---|---|---|---|
| P0 | Reset à usage unique : transaction atomique, verrou du token, changement du mot de passe et révocation des refresh tokens ensemble. | Implémenté dans `apps/accounts/views.py`. | Deux POST concurrents avec des connexions PostgreSQL indépendantes; exactement un succès; refresh token révoqué. |
| P0 | Stock : interdire PATCH/PUT direct du niveau; enregistrer création et import comme mouvements traçables. | Implémenté dans `apps/resources/serializers.py`, `apps/treasury/stock.py` et `apps/treasury/models.py`. | Tests API PATCH/PUT, création, import, contre-passation et alertes de stock négatif. |
| P0 | Import : limiter taille/lignes, empreinte idempotente par secteur, transaction SQL et détail d'audit. | Implémenté dans `apps/imports/`. Migration `0002` ajoutée. | Import de 10 000 lignes, rejeu, erreur partielle, rollback sur exception; migration PostgreSQL. |
| P0 | Tâches : vérifier le secteur de l'assigné à chaque écriture. | Implémenté dans `apps/tasks/serializers.py`. | Tests API de création, modification et changement de secteur. |
| P0 | Audit : filtrer par secteur et réserver la lecture transverse à `audit.global`. | Implémenté dans `apps/audit/`; migration `0003` ajoutée. | Tests lecteur sectoriel/global; définir une stratégie de consultation des anciennes entrées sans secteur. |
| P0 | Échecs de connexion : cache partagé Redis en production et incrément atomique. | Implémenté dans `apps/accounts/verrouillage.py` et `spi_pme/settings.py`. | Huit échecs depuis plusieurs processus contre Redis réel. Redis absent localement. |
| P0 | Suppression financière : refus par modèle et queryset, plus refus d'actions admin. | Implémenté dans `apps/treasury/models.py`; admin déjà en lecture seule. | Tests ORM instance/queryset et admin. |
| P1 | Prévisions : horizon strictement entier, 1–52 semaines. | Implémenté côté API et moteur. | Cas négatif, nul, décimal, excessif et borne valide. |
| P1 | Email/reset : refuser console en production, exiger SMTP et URL HTTPS; ne pas mettre le jeton reset dans une URL. | Implémenté; Android affiche la saisie du code reçu. | Tests des settings et emails; configuration réelle du fournisseur en préproduction. |
| P1 | `select_for_update` : ne verrouiller que dans les écritures atomiques. | GET configuration corrigé; chemins d'écriture dans `atomic`. | Suite de concurrence exécutée contre le PostgreSQL isolé. |
| P2 | Préconditions de concurrence obligatoires sur toutes les routes versionnées. | Non activées par défaut; Android sait déjà fournir `If-Match` pour les ressources. | Décision humaine sur la compatibilité des autres clients/endpoints avant activation globale. |

## Jalons de validation

1. Vérifier syntaxe, imports et génération de migrations (`makemigrations --check --dry-run`).
2. Appliquer les migrations uniquement à la base jetable `spi_pme_test_security`.
3. Exécuter les tests ciblés PostgreSQL; documenter les tests indisponibles sans les simuler.
4. Exécuter la suite backend complète.
5. Exécuter les tests/build Android, vérifier les DTO et les statuts HTTP; effectuer un test visuel sur appareil séparément.
6. Revoir `git status`, les diffs et les fichiers non suivis; ne pas toucher aux changements préexistants.

## Hors périmètre sans accord

Activer globalement les préconditions de modification, reclasser l'historique d'audit, changer les règles financières, modifier l'architecture ou les contrats API, configurer un fournisseur email/Redis réel, effectuer un commit, push ou déploiement.
