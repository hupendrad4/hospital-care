from rest_framework.exceptions import APIException


class Conflict(APIException):
    """What is on screen is out of date, or someone else was first."""

    status_code = 409
    default_code = "conflict"
    default_detail = "Someone else changed this just now. Look at it again"
