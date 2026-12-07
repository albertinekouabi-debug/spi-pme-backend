"""
Registre d'OUTILS de l'assistant — « l'intelligence ne modifie jamais directement la base » (Axes 5.5 et 6).

Garanties (chacune couverte par un test) :
 * LISTE BLANCHE FERMÉE : seuls les outils déclarés ici existent ; aucun outil ne prend de commande, de SQL ni de texte interprété.
 * ARGUMENTS STRICTS : schéma par outil ; clés inconnues refusées (impossible de glisser `statut="validee"`), types, bornes,
   normalisation Unicode, caractères de contrôle refusés, taille globale plafonnée.
 * AUCUN ACCÈS DIRECT : chaque outil appelle les règles métier existantes ; une transaction n'est JAMAIS créée validée (brouillon seulement,
   la validation reste humaine via le workflow normal).
 * PERMISSIONS : celles de l'UTILISATEUR, vérifiées à la proposition ET à la confirmation ; l'assistant n'a aucun droit propre.
 * SIMULATION : `executer(..., simuler=True)` applique toutes les validations sans rien écrire.
"""
import datetime
import decimal
import json
import unicodedata
from dataclasses import dataclass, field
from typing import Callable

from rest_framework.exceptions import ValidationError

from apps.core import periodes
from apps.core.fuseau import aujourdhui_local, fuseau_metier
from apps.core.models import Secteur

TAILLE_MAX_ARGUMENTS = 8000
MONTANT_MAX = decimal.Decimal("1000000000000")


@dataclass(frozen=True)
class Champ:
    type: str
    requis: bool = False
    min: float = None
    max: float = None
    choix: tuple = ()
    defaut: object = None
    aide: str = ""

    def documentation(self):
        d = {"type": self.type, "requis": self.requis, "aide": self.aide}
        if self.choix:
            d["valeurs"] = list(self.choix)
        if self.min is not None:
            d["min"] = self.min
        if self.max is not None:
            d["max"] = self.max
        return d


def nettoyer_texte(valeur, long=False, minimum=0, maximum=200, champ="texte"):
    """Texte normalisé (NFC), sans caractères de contrôle (sauf \\n \\t en texte long), longueur bornée."""
    if not isinstance(valeur, str):
        raise ValidationError({champ: "texte attendu."})
    v = unicodedata.normalize("NFC", valeur).strip()
    if any(unicodedata.category(c).startswith("C") and not (long and c in "\n\t") for c in v):
        raise ValidationError({champ: "caractères de contrôle interdits."})
    if not minimum <= len(v) <= maximum:
        raise ValidationError({champ: f"entre {minimum} et {maximum} caractères."})
    return v


def _valider_champ(nom, ch, v):
    if ch.type in ("texte", "texte_long"):
        return nettoyer_texte(v, ch.type == "texte_long", int(ch.min or 0), int(ch.max or 200), nom)
    if ch.type == "enum":
        if v not in ch.choix:
            raise ValidationError({nom: f"valeur parmi : {', '.join(ch.choix)}."})
        return v
    if ch.type == "entier":
        if isinstance(v, bool) or not isinstance(v, int) or not (ch.min or 0) <= v <= (ch.max or 2**31):
            raise ValidationError({nom: "entier dans les bornes attendu."})
        return v
    if ch.type == "decimal":
        if isinstance(v, bool) or not isinstance(v, (int, str, float)):
            raise ValidationError({nom: "nombre attendu."})
        try:
            d = decimal.Decimal(str(v))
        except decimal.InvalidOperation:
            raise ValidationError({nom: "nombre attendu."})
        if not d.is_finite() or d != d.quantize(decimal.Decimal("0.01")):
            raise ValidationError({nom: "nombre fini avec au plus 2 décimales attendu."})
        if not decimal.Decimal(str(ch.min if ch.min is not None else 0)) < d <= MONTANT_MAX:
            raise ValidationError({nom: "montant hors bornes (strictement positif, au plus 10^12)."})
        return d.quantize(decimal.Decimal("0.01"))
    if ch.type == "date":
        try:
            d = datetime.date.fromisoformat(v) if isinstance(v, str) and len(v) == 10 else None
        except ValueError:
            d = None
        if d is None or not (2000 <= d.year <= 2100):
            raise ValidationError({nom: "date AAAA-MM-JJ (années 2000 à 2100) attendue."})
        return d
    raise ValidationError({nom: "type de champ non géré."})


def valider_arguments(outil, brut):
    if not isinstance(brut, dict):
        raise ValidationError({"arguments": "objet JSON attendu."})
    if len(json.dumps(brut, default=str)) > TAILLE_MAX_ARGUMENTS:
        raise ValidationError({"arguments": "trop volumineux."})
    inconnus = set(brut) - set(outil.schema)
    if inconnus:
        raise ValidationError({"arguments": f"champs non autorisés pour cet outil : {sorted(inconnus)}"})
    res = {}
    for nom, ch in outil.schema.items():
        if nom not in brut or brut[nom] in (None, ""):
            if ch.requis:
                raise ValidationError({nom: "champ obligatoire."})
            if ch.defaut is not None:
                res[nom] = ch.defaut
            continue
        res[nom] = _valider_champ(nom, ch, brut[nom])
    return res


@dataclass(frozen=True)
class Outil:
    nom: str
    libelle: str
    description: str
    permission: str
    sensible: bool
    schema: dict = field(default_factory=dict)
    executer: Callable = None
    resume: Callable = None

    def documentation(self):
        return {"nom": self.nom, "libelle": self.libelle, "description": self.description, "permission": self.permission,
                "sensible": self.sensible, "arguments": {k: c.documentation() for k, c in self.schema.items()}}


def _creer_tache(secteur, utilisateur, a, simuler):
    from apps.tasks.models import Tache

    if a.get("echeance") and a["echeance"] < aujourdhui_local():
        raise ValidationError({"echeance": "l'échéance ne peut pas être dans le passé."})
    if simuler:
        return {}
    t = Tache.objects.create(secteur=secteur, titre=a["titre"], description=a.get("description", ""), categorie=a.get("categorie", ""),
                             priorite=a["priorite"], echeance=a.get("echeance"), createur=utilisateur, statut="a_faire")
    return {"type": "Tache", "id": t.pk}


def _preparer_transaction(secteur, utilisateur, a, simuler):
    from apps.registry.models import Entite
    from apps.treasury import workflow
    from apps.treasury.models import Transaction

    date = datetime.datetime.combine(a["date_transaction"], datetime.time(12, 0), tzinfo=fuseau_metier())
    try:
        workflow.assurer_periode_ouverte(secteur, date)
    except workflow.ErreurWorkflow as e:
        raise ValidationError({"date_transaction": str(e)})
    entite = None
    if a.get("entite_id") is not None:
        entite = Entite.objects.filter(pk=a["entite_id"], secteur=secteur).first()
        if entite is None:
            raise ValidationError({"entite_id": "entité introuvable dans ce secteur."})
    if simuler:
        return {}
    kw = {"mode_paiement": a["mode_paiement"]} if a.get("mode_paiement") else {}
    t = Transaction(type=a["type"], montant=a["montant"], date_transaction=date, secteur=secteur, entite=entite, auteur=utilisateur,
                    description=a.get("description", ""), reference=a.get("reference", ""), statut="brouillon", origine="en_ligne", **kw)
    t.save()  # BROUILLON : aucun effet de stock, aucune déclaration ; la validation reste un acte humain via le workflow normal
    return {"type": "Transaction", "id": t.pk, "statut": t.statut}


def _cloturer_periode(secteur, utilisateur, a, simuler):
    verrouille = Secteur.objects.select_for_update().get(pk=secteur.pk)
    if simuler:
        periodes.controler_cloture(verrouille, a["date_cloture"])  # MÊMES règles que l'exécution, rien n'est écrit
        return {}
    periodes.cloturer_periode(verrouille, a["date_cloture"], utilisateur, origine="assistant")
    return {"type": "Secteur", "id": verrouille.pk, "date_cloture": a["date_cloture"].isoformat()}


OUTILS = {o.nom: o for o in (
    Outil("creer_tache", "Créer une tâche", "Crée une tâche « à faire » dans le secteur.", "tasks.write", False,
          {"titre": Champ("texte", True, 3, 200, aide="Intitulé de la tâche"),
           "description": Champ("texte_long", False, 0, 2000), "categorie": Champ("texte", False, 0, 80),
           "priorite": Champ("enum", False, choix=("basse", "moyenne", "haute"), defaut="moyenne"),
           "echeance": Champ("date", False, aide="AAAA-MM-JJ, pas dans le passé")},
          _creer_tache, lambda a: f"Créer la tâche « {a['titre']} » (priorité {a['priorite']}" + (f", échéance {a['echeance']:%d/%m/%Y}" if a.get("echeance") else "") + ")"),
    Outil("preparer_transaction", "Préparer une transaction (brouillon)", "Prépare un BROUILLON de transaction ; sa validation reste un acte humain.",
          "treasury.write", False,
          {"type": Champ("enum", True, choix=("entree", "sortie")), "montant": Champ("decimal", True, 0, aide="strictement positif, 2 décimales"),
           "date_transaction": Champ("date", True), "description": Champ("texte", False, 0, 200), "reference": Champ("texte", False, 0, 60),
           "mode_paiement": Champ("enum", False, choix=("especes", "virement", "mobile_money", "cheque", "carte", "autre")),
           "entite_id": Champ("entier", False, 1, 2**31 - 1)},
          _preparer_transaction,
          lambda a: f"Préparer un brouillon de {'recette' if a['type'] == 'entree' else 'dépense'} de {a['montant']} au {a['date_transaction']:%d/%m/%Y}"),
    Outil("cloturer_periode", "Clôturer une période", "Clôture la période comptable du secteur jusqu'à la date indiquée (irréversible sans réouverture motivée).",
          "treasury.close", True, {"date_cloture": Champ("date", True)}, _cloturer_periode,
          lambda a: f"Clôturer la période comptable jusqu'au {a['date_cloture']:%d/%m/%Y}"),
)}
