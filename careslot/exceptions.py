"""Project-wide exception used by the service layer.

Service functions (booking, cancelling, visits, reminders ...) raise
:class:`ServiceError` when a business rule is broken, for example "this slot
was just taken". Because it subclasses DRF's ``APIException``, Django REST
Framework automatically turns it into a JSON response such as::

    HTTP 409  {"detail": "Sorry, this slot was just taken. Please choose another one."}

Raising it inside ``transaction.atomic()`` also rolls back the transaction.
"""
from rest_framework import status
from rest_framework.exceptions import APIException


class ServiceError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "The request could not be completed."
    default_code = "invalid"

    def __init__(self, detail=None, status_code: int | None = None, code: str | None = None):
        super().__init__(detail=detail, code=code)
        if status_code is not None:
            self.status_code = status_code
