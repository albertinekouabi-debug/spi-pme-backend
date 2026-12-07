# Audit sécurité et intégrité SPI-PME

## Résumé exécutif

L'examen du code confirme plusieurs défauts de protection qui exposaient des chemins d'écriture ou de lecture. Des correctifs ont été apportés dans l'arbre de travail pour le reset de mot de passe, les écritures de stock et leur import, l'affectation des tâches, l'audit sectoriel, le verrouillage de compte et les prévisions. La suppression directe des écritures financières par ORM a également été bloquée.

**État : correctifs présents, validation automatique incomplète.** Aucun déploiement, test visuel Android ou test de production n'a été effectué. Les changements préexistants dans les dépôts sont conservés.

### Priorités absolues

1. Obtenir et examiner les résultats des tests ciblés PostgreSQL et de la suite backend complète.
2. Exécuter le test de verrouillage multiprocessus avec un Redis réellement partagé; Redis n'est pas disponible dans l'environnement observé.
3. Vérifier en préproduction les réglages Redis, SMTP et HTTPS, puis valider la synchronisation Android sur un appareil.

## Périmètre et protection des données

- Dépôts examinés : backend `C:\Android\spi_pme_backend` et Android `C:\Android\spi_pme_android`.
- Branche observée : `main`; changements locaux préexistants présents. Aucun changement staged constaté lors de la vérification initiale; aucun commit ni push n'a été effectué.
- Aucun fichier `.env`, `local.properties`, secret, base réelle ou identifiant de production n'a été lu.
- Aucun fichier de sauvegarde PostgreSQL n'a été trouvé à la racine des deux dépôts lors de la recherche par nom. Cette vérification ne constitue pas un inventaire exhaustif du disque.
- Un cluster local dédié PostgreSQL 18.1 a été initialisé sur `127.0.0.1:55432`; la base autorisée par `settings_test.py` est `spi_pme_test_security`. Les tests refusent désormais toute autre base, tout autre utilisateur, hôte ou port.

## Statut des dix risques examinés

| # | Risque | Statut | Preuve et portée | Correctif présent / reste à faire |
|---|---|---|---|---|
| 1 | Réutilisation concurrente du jeton de reset | Confirmé | Le jeton était consommé avec changement de mot de passe et révocation des sessions sans verrou de ligne garantissant l'unicité d'un usage concurrent. | Vue de confirmation atomique avec `select_for_update`; test concurrent PostgreSQL ajouté, résultat non encore validé. |
| 2 | Stock modifié sans mouvement métier | Confirmé | Le champ de stock était modifiable par l'API et les valeurs d'import pouvaient être persistées sans mouvement correspondant. | Édition API refusée, stock initial et import transformés en transactions tracées, stock en lecture seule dans Django Admin. Le test ciblé est en cours; la suite complète n'est pas validée. |
| 3 | Import non idempotent / écritures partielles | Confirmé | Aucun identifiant de contenu unique et aucune transaction englobante ne protégeaient un rejeu ou une erreur pendant l'import. | Empreinte SHA-256 unique par secteur, transaction, verrou du secteur et mouvement d'ajustement; tests de rejeu et de 10 000 lignes ajoutés, résultats non validés. |
| 4 | Affectation de tâche intersectorielle | Confirmé | La validation de la tâche contrôlait son secteur sans garantir que l'assigné y appartenait. | Validation de l'assigné lors de la création et de la modification; test API ajouté, résultat non validé. |
| 5 | Lecture globale du journal d'audit | Confirmé | Un auditeur sectoriel pouvait consulter des événements d'autres secteurs. | Champ secteur sur les événements, filtre par périmètre et permission `audit.global`; tests sectoriel/global présents. Les lignes historiques sans secteur restent accessibles seulement aux lecteurs globaux. |
| 6 | Verrouillage de compte local à un processus et non atomique | Confirmé | Le compteur dépendait du cache local au processus et son incrément pouvait perdre des mises à jour concurrentes. | Incrément atomique du cache et Redis obligatoire en production. Le test multiprocessus exige Redis; Redis absent ici, donc garantie non validée en exécution. |
| 7 | Horizon de prévision non borné | Confirmé | La valeur de l'horizon atteignait le moteur sans borne de validation. | Validation API et moteur pour un entier de 1 à 52; tests des valeurs invalides ajoutés. Résultats non validés. |
| 8 | Backend email console en production | Confirmé comme risque de configuration | Le backend console pouvait écrire les messages contenant les jetons dans les journaux à la place de les envoyer. | La production refuse le backend console et exige SMTP configuré; tests de démarrage ajoutés, résultats non validés. Le fournisseur SMTP de déploiement reste à configurer. |
| 9 | Jeton de reset dans une URL | Confirmé | Le jeton de réinitialisation était transporté dans un lien/query string, susceptible d'apparaître dans les journaux et historiques. | L'email de reset transmet désormais un code à saisir dans l'application; l'Android a été aligné. Les liens de vérification email restent des URLs, HTTPS est exigé hors debug. Tests non validés. |
| 10 | Verrous `select_for_update` hors transaction | Risque ciblé confirmé, autres usages à revalider | Le chemin GET de configuration sectorielle utilisait la même méthode verrouillée que les écritures. | GET sans verrou; écritures restent dans `atomic`. Les autres usages recensés sont dans les services transactionnels, mais l'exécution PostgreSQL dédiée n'a pas encore confirmé la couverture de bout en bout. |

### Défaut financier complémentaire

Les contrôles Django Admin seuls ne bloquaient pas la suppression directe des factures et transactions par ORM. Les méthodes `delete()` des modèles et `QuerySet.delete()` sont maintenant refusées. Des tests d'instance et de queryset sont ajoutés; ils ne sont pas encore validés. Les suppressions SQL directes hors ORM ne sont pas couvertes par ce mécanisme.

## Risques conditionnels et décisions restantes

- `EXIGER_PRECONDITION_MODIFICATION` reste désactivé par défaut pour préserver les clients historiques. L'Android transmet `If-Match` pour les modifications de ressources et implémente la file hors ligne; le serveur sait refuser les versions périmées. Rendre l'en-tête obligatoire pour toutes les routes est une décision de contrat API et n'a pas été appliqué.
- La disponibilité effective de Redis, du SMTP et du domaine HTTPS dépend du déploiement. Les variables de production n'étaient pas présentes dans l'environnement local; aucune conclusion n'est tirée sur leur configuration de production.
- La migration place les événements d'audit existants sans secteur à `NULL`; les rendre visibles à des lecteurs sectoriels nécessite une stratégie de rattachement contrôlée, sans quoi cela pourrait divulguer des événements.
- Les garanties transactionnelles/concurrentes doivent être vérifiées sur PostgreSQL. SQLite ou le cache local ne constituent pas une preuve.
- Les corrections ne sont pas une preuve de conformité réglementaire ou de préparation à la production.

## Compatibilité Android

Le parcours Android de reset demande maintenant un code email et le transmet au même endpoint de confirmation. Le contrat JSON reste `token` et `nouveau_mot_de_passe`; aucune modification du schéma de requête n'a été introduite. Le client transporte déjà des versions et `If-Match` dans le flux de modification de ressource et sait traiter les conflits de la file hors ligne. Build, tests Android et vérification sur appareil restent à exécuter.

## État de validation

Un premier test analytique lancé antérieurement est resté sans résultat exploitable et a été interrompu. La suite ciblée PostgreSQL couvrant reset concurrent, suppression financière, imports, tâches, audit et ressources est en cours; aucun succès n'est annoncé avant son résultat réel. Redis multiprocessus n'est pas exécutable sans Redis.
