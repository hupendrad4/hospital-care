"""The waiting-room screen: a plain page, so that old TV browsers can show it.

There is no sign-in. The long key in the address is the only way in, so the answer holds
token numbers, doctors and rooms, and a short name only if the hospital chose that.
"""

from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from care.emr.models.scheduling.schedule import SchedulableResource
from care.emr.models.scheduling.token import TokenSubQueue
from care.utils.time_util import care_now
from django.http import Http404, HttpResponse, JsonResponse
from django.utils.timezone import localtime
from django.views.decorators.http import require_GET

from care_opd import opd
from care_opd.models import Call, Screen

NEXT = 5
RECENT = timedelta(seconds=60)


@lru_cache
def html():
    return (Path(__file__).parent / "tv.html").read_text(encoding="utf-8")


def private(response):
    response["Cache-Control"] = "no-store"
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex"
    return response


def screen_for(key):
    screen = Screen.objects.select_related("facility").filter(key=key).first()
    if not screen:
        raise Http404
    return screen


@require_GET
def page(request, key):
    screen_for(key)
    return private(HttpResponse(html()))


def short_name(name):
    first, *rest = (name or "").split()[:6] or [""]
    return f"{first} {rest[-1][0]}." if rest else first


@require_GET
def data(request, key):
    screen = screen_for(key)
    chosen = screen.doctors.filter(user__deleted=False, user__is_active=True)
    everyone = not chosen.exists()
    if everyone:
        chosen = SchedulableResource.objects.filter(
            facility=screen.facility,
            resource_type=opd.PRACTITIONER,
            user__deleted=False,
            user__is_active=True,
        )
    doctors = list(
        chosen.select_related("user").order_by("user__first_name", "user__last_name")
    )
    lists = {}
    for resource_id, token, booking, state in sorted(
        opd.todays(doctors), key=opd.order
    ):
        lists.setdefault(resource_id, []).append((token, booking, state))
    rooms = {
        room.resource_id: room.name
        for room in TokenSubQueue.objects.filter(
            resource__in=doctors, status=opd.ACTIVE
        ).order_by("-created_date")
    }

    def show(token):
        shown = {"token": opd.label(token)}
        if screen.show_names and token.patient:
            shown["name"] = short_name(token.patient.name)
        return shown

    boards, where = [], {}
    for doctor in doctors:
        rows = lists.get(doctor.pk, [])
        inside = [t for t, _, state in rows if state == opd.INSIDE and t]
        waiting = [t for t, _, state in rows if state == opd.WAITING]
        if everyone and not inside and not waiting:
            continue
        board = {
            "id": str(doctor.external_id),
            "doctor": opd.doctor_name(doctor.user),
            "room": rooms.get(doctor.pk, ""),
            "now": [show(token) for token in inside],
            "next": [show(token) for token in waiting[:NEXT]],
            "more": max(len(waiting) - NEXT, 0),
        }
        boards.append(board)
        where |= {token.pk: (board, token) for token in inside}
    calls = Call.objects.filter(
        token__in=list(where), at__gte=care_now() - RECENT
    ).order_by("at")
    return private(
        JsonResponse(
            {
                "hospital": screen.facility.name,
                "screen": screen.name,
                "time": localtime().strftime("%H:%M"),
                "language": screen.language,
                "speak": screen.speak,
                "boards": boards,
                "calls": [
                    {
                        "id": call.pk,
                        **show(where[call.token_id][1]),
                        "doctor": where[call.token_id][0]["doctor"],
                        "room": where[call.token_id][0]["room"],
                    }
                    for call in calls
                ],
            }
        )
    )
