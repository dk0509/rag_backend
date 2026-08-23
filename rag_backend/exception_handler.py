from rest_framework.response import Response
from rest_framework.views import exception_handler

from billing.exceptions import InsufficientCredits


def api_exception_handler(exc, context):
    if isinstance(exc, InsufficientCredits):
        return Response({"detail": str(exc)}, status=402)
    return exception_handler(exc, context)
