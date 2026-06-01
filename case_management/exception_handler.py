import re

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


def custom_exception_handler(exc, context):
    r"""Convert Django-layer exceptions into proper 400 responses.

    DRF's default handler only covers ``APIException`` subclasses plus
    Django's ``Http404`` and ``PermissionDenied``.  Database integrity
    errors and Django model ``ValidationError``\s therefore surface as
    500s.  This handler intercepts them and returns the appropriate 4xx
    status code so that API consumers can distinguish bad input from
    server errors.
    """

    if isinstance(exc, DjangoValidationError):
        if hasattr(exc, "message_dict"):
            detail = exc.message_dict
        else:
            detail = exc.messages
        exc = DRFValidationError(detail=detail)

    elif isinstance(exc, IntegrityError):
        detail = _integrity_error_detail(exc)
        return Response(
            {"detail": detail},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return drf_exception_handler(exc, context)


_UNIQUE_RE = re.compile(
    r"duplicate key value violates unique constraint"
    r'.*?DETAIL:\s*Key \((?P<fields>.+?)\)=\((?P<values>.+?)\) already exists',
    re.DOTALL,
)


def _integrity_error_detail(exc):
    """Try to produce a human-readable message from an IntegrityError."""
    text = str(exc)
    match = _UNIQUE_RE.search(text)
    if match:
        fields = match.group("fields")
        values = match.group("values")
        return (
            f"A record with {fields} = {values} already exists. "
            "Please use a unique value."
        )
    return "A database integrity error occurred. Please check your input for duplicates or missing required fields."
