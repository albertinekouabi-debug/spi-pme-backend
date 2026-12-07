# Tests de sécurité PostgreSQL — SPI-PME

## Environnement isolé

- Serveur de test : PostgreSQL 18.1, écoute sur `127.0.0.1:55432`.
- Base applicative de test autorisée : `spi_pme_test_security`.
- Rôle de test : `spi_test`.
- `settings_test.py` désactive dotenv et refuse toute autre combinaison base/utilisateur/hôte/port. Django crée sa base de test à partir de cette base isolée.
- Aucun test n'a été dirigé vers le port PostgreSQL standard 5432; aucune base de production n'a été utilisée.
- Redis n'est pas installé/disponible dans cet environnement; les tests multiprocessus Redis doivent être explicitement marqués non exécutés ou ignorés avec leur raison.

## Exécution constatée

| Commande / contrôle | Résultat observé |
|---|---|
| Initialisation du cluster local dédié | Effectuée dans le dossier de session, sans réutiliser un cluster existant. |
| `pg_isready` sur `127.0.0.1:55432` | A accepté les connexions. |
| Requête PostgreSQL `SELECT current_database(), version()` sur la base de test | PostgreSQL 18.1 confirmé. |
| Test analytique lancé antérieurement | Resté sans sortie exploitable; interrompu. Aucun succès revendiqué. |
| Suite ciblée PostgreSQL (reset concurrent, suppressions, import, tâches, audit, ressources) | Lancée; résultat final non disponible à la rédaction de ce rapport. |
| Test de huit échecs multiprocessus avec Redis | Non exécuté : Redis absent. Le test est codé pour échouer à exiger Redis seulement lorsqu'il est explicitement activé; sinon il est marqué ignoré. |
| Suite complète backend / Android | Pas encore exécutée. |

## Tests ajoutés ou renforcés

- `apps/accounts/tests/test_reinitialisation_concurrente.py` : deux confirmations simultanées du même jeton, connexions distinctes, exige PostgreSQL.
- `apps/accounts/tests/test_verrouillage_multiprocessus.py` : huit processus indépendants sur cache Redis partagé; pas de simulation LocMem.
- `apps/resources/tests/test_resources.py` : refus du stock direct via PATCH et PUT; création initiale matérialisée par mouvement.
- `apps/imports/tests/test_imports.py` : mouvement d'ajustement, rejeu idempotent, fichier de 10 000 lignes avec erreurs partielles.
- `apps/tasks/tests/test_tasks.py` : refus d'assignation hors secteur à la création et à la modification.
- `apps/audit/tests/test_audit.py` : isolation sectorielle et permission `audit.global`.
- `apps/analytics/tests/test_api_analytics.py` et `test_qualite_moteurs.py` : horizons invalides à l'API et dans le moteur.
- `apps/treasury/tests/test_immutabilite_financiere.py` : suppression directe et suppression par queryset de transactions et factures.
- `apps/core/tests/test_settings_securite.py` : démarrage production refusé sans Redis, avec backend console ou sans URL HTTPS.

## Matrice obligatoire — état réel

| Cas | Test correspondant | État |
|---|---|---|
| Deux resets concurrents avec le même jeton | `test_reinitialisation_concurrente.py` | Ajouté; exécution PostgreSQL en cours/non confirmée. |
| Huit échecs de connexion distribués sur plusieurs processus | `test_verrouillage_multiprocessus.py` | Ajouté; bloqué en l'absence de Redis. |
| Stock direct via PATCH et PUT | `test_resources.py` | Ajouté; résultat non confirmé. |
| Import de 10 000 lignes | `test_imports.py` | Ajouté; résultat non confirmé. |
| Réimport du même contenu | `test_imports.py` | Ajouté; résultat non confirmé. |
| Import partiel avec validation invalide | `test_imports.py` | Tests existants renforcés; résultat non confirmé. |
| Affectation de tâche intersectorielle | `test_tasks.py` | Ajouté; résultat non confirmé. |
| Audit sectoriel et accès global explicite | `test_audit.py` | Présent; résultat non confirmé. |
| `select_for_update` sous PostgreSQL | Tests de workflows et de concurrence existants | Suite non confirmée. |
| Horizon négatif, nul, décimal et excessif | Tests moteur et endpoint | Ajoutés; résultat non confirmé. |
| Double contre-passation et avoir excessif | Tests de workflow préexistants à inclure dans la suite ciblée | Résultat non confirmé. |
| Concurrence des opérations financières | Tests PostgreSQL existants | Résultat non confirmé. |
| Suppression via ORM et admin | `test_immutabilite_financiere.py`, `test_admin.py` | Couverture présente; résultat non confirmé. |
| Email, URL et settings de production | Tests auth/settings | Présents ou ajoutés; résultat non confirmé. |
| Compatibilité API/Android | DTO, `If-Match` et tests hors ligne existants | Contrat lu; build et test appareil non exécutés. |

## Commande ciblée lancée

La suite ciblée lancée dans l'environnement dédié est :

```powershell
python -m pytest -q apps\accounts\tests\test_reinitialisation_concurrente.py apps\treasury\tests\test_immutabilite_financiere.py apps\imports\tests\test_imports.py apps\tasks\tests\test_tasks.py apps\audit\tests\test_audit.py apps\resources\tests\test_resources.py
```

Les variables de connexion utilisées pointaient explicitement vers `spi_pme_test_security`, l'utilisateur `spi_test`, `127.0.0.1:55432`. Ne pas considérer cette commande comme réussie tant que la sortie finale n'est pas obtenue.
