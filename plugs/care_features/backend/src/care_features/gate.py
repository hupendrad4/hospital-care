"""Closes the doors of parts that are switched off, on the server.

Only the doors: prices, bed charges and payments already on their way go on as before,
and nothing stored is touched. So a part can come back later as it was.
"""

import json
from urllib.parse import unquote, urlsplit

from django.http import JsonResponse
from django.urls import Resolver404, resolve

from care_features.catalogue import PARTS
from care_features.features import off, refusal

STAYS_OPEN = (
    # The payment company tells about a payment made before the part was closed.
    "api/care_books/online/message/",
    # The GST number a bill must show.
    "api/care_books/facility/(?P<facility_external_id>[^/.]+)/upi/",
)
BATCH = "care.emr.api.viewsets.batch_request"


def closed(match, keys):
    if any(match.route.startswith(route) for route in STAYS_OPEN):
        return None
    for key in keys:
        if PARTS[key].app and match.route.startswith(f"api/{PARTS[key].app}/"):
            return key
    return None


def closed_in_batch(body, keys):
    """CARE runs several requests sent as one without coming back to this gate."""
    try:
        requests = body["requests"]
        paths = [unquote(urlsplit(item["url"]).path) for item in requests]
    except (ValueError, KeyError, TypeError, AttributeError):
        return None  # CARE itself answers what is wrong with it.
    for path, item in zip(paths, requests, strict=True):
        try:
            match = resolve(path)
        except Resolver404:
            continue
        if getattr(match.func, "__module__", "") == BATCH:
            key = closed_in_batch(item.get("body"), keys)
        else:
            key = closed(match, keys)
        if key:
            return key
    return None


def read(request):
    try:
        return json.loads(request.body)
    except ValueError:
        return None


class Gate:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        match = request.resolver_match
        if not match.route.startswith("api/"):
            return None
        keys = off()
        if not keys:
            return None
        key = closed(match, keys)
        if not key and getattr(view, "__module__", "") == BATCH:
            key = closed_in_batch(read(request), keys)
        if key:
            return JsonResponse({"detail": refusal(key), "feature": key}, status=403)
        return None
