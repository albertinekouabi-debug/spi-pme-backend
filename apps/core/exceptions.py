"""
Gestionnaire d'exception DRF centralisé — format d'erreur homogène exigé au §14.1 :
« code, message, détail des champs invalides le cas échéant ».
"""
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import ProtectedError
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.views import exception_handler


class ConflitReference(APIException):
    """409 : l'opération est refusée parce que l'objet est référencé ailleurs (intégrité du grand livre)."""

    status_code = 409
    default_detail = "Opération impossible : l'élément est référencé par d'autres enregistrements."
    default_code = "conflit_reference"


def _traduire(exc):
    """Convertit deux exceptions Django, jusqu'ici converties en HTTP 500, en réponses métier explicites."""
    if isinstance(exc, ProtectedError):
        types = sorted({o._meta.verbose_name for o in exc.protected_objects})
        return ConflitReference(
            f"Suppression impossible : cet élément est référencé par {len(exc.protected_objects)} "
            f"enregistrement(s) ({', '.join(types)}). Archivez-le ou contre-passez d'abord les écritures liées."
        )
    if isinstance(exc, DjangoValidationError):
        return ValidationError(exc.message_dict if hasattr(exc, "error_dict") else exc.messages)
    return exc


def spi_pme_exception_handler(exc, context):
    exc = _traduire(exc)
    response = exception_handler(exc, context)
    if response is None:
        return response

    detail = response.data
    champs_invalides = None
    message = "Une erreur est survenue."

    if isinstance(detail, dict):
        # DRF renvoie {"champ": [...]} pour les erreurs de serializer, mais un
        # ValidationError levé à la main (ex. `raise ValidationError({"x": "texte"})`)
        # garde une chaîne simple par champ, pas une liste — les deux formes
        # doivent être traitées comme des erreurs de champs, pas ignorées.
        if "detail" not in detail:
            champs_invalides = {
                cle: (valeurs if isinstance(valeurs, list) else [valeurs])
                for cle, valeurs in detail.items()
            }
            message = "Certains champs sont invalides."
        else:
            message = str(detail.get("detail", message))
    elif isinstance(detail, list) and detail:
        message = str(detail[0])

    response.data = {
        "code": response.status_code,
        "message": message,
        "champs_invalides": champs_invalides,
    }
    return response
