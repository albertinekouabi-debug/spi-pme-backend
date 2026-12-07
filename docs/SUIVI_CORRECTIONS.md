# Suivi des corrections sécurité — SPI-PME

## État synthétique

Les correctifs ci-dessous sont présents dans l'arbre de travail. **Aucun n'est déclaré validé par les tests** tant qu'une sortie de test exploitable n'est pas enregistrée. Aucun commit n'a été créé.

| Sujet | État code | Tests | Risque restant |
|---|---|---|---|
| Reset atomique / jeton usage unique | Modifié | Test concurrent PostgreSQL ajouté; non confirmé | Rejeu concurrent doit prouver exactement un succès; Redis/SMTP non testés. |
| Révocation des refresh tokens | Comportement existant conservé dans la transaction du reset | Test existant | Access tokens déjà émis restent valides jusqu'à expiration, selon le contrat actuel. |
| Stock et audit des mouvements | Modifié | PATCH/PUT, création et import couverts par tests ajoutés | Vérifier les scénarios métier et les alertes sur sorties négatives sans plafonner le stock. |
| Import transactionnel/idempotent | Modifié; migration d'empreinte ajoutée | 10 000 lignes, rejeu, partiel | Exécuter migration et tests sur PostgreSQL; vérifier statut HTTP 200 au rejeu. |
| Assignation des tâches | Modifié | Création et modification intersectorielles ajoutées | La suite doit confirmer les rôles et les utilisateurs multi-secteurs. |
| Isolation journal d'audit | Modifié; migration secteur ajoutée | Accès local/global présent | Événements historiques sans secteur réservés aux auditeurs globaux jusqu'à décision de backfill. |
| Verrouillage compte | Incrément atomique; Redis obligatoire en production | Test processus ajouté | Non validé faute de Redis disponible; pas de preuve multiprocessus locale. |
| Horizon analytique | Modifié API et moteur | Cas invalides ajoutés | Exécuter suite analytique; vérifier bornes et comportement JSON. |
| Email production / HTTPS | Garde-fous modifiés | Tests de configuration ajoutés | Aucune configuration réelle SMTP/Redis/domaine évaluée. |
| Suppression transactions/factures | Instance et queryset refusés; admin en lecture seule | Tests ajoutés/existants | Tester aussi via Django Admin; les accès SQL directs ne sont pas couverts par l'ORM. |
| Concurrence optimiste globale | Non modifiée | Tests existants | Option serveur désactivée par défaut; décision requise sur la compatibilité contractuelle. |
| Application Android | Écran reset aligné sur le code email | Aucun build exécuté | Compiler, tester le parcours API, puis vérifier sur appareil. |

## Changements préexistants préservés

Les modifications déjà présentes au début de la mission, notamment dans les vues d'intelligence/trésorerie, l'admin financier, leurs tests et `preparer_archive.ps1`, n'ont pas été réinitialisées ni écrasées. L'état Git doit être relu avant toute intégration; aucun nettoyage destructif n'a été effectué.

## Prochaine action

Récupérer la sortie finale de la suite ciblée PostgreSQL en cours. Si elle reste bloquée, documenter la cause observée et relancer uniquement après identification du blocage; ne pas convertir un timeout en résultat positif. Ensuite exécuter `makemigrations --check --dry-run`, les migrations/tests backend complets et le build Android, dans cet ordre.
