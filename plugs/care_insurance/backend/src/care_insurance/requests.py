"""Insurance requests that patients send from their own account."""

import base64
import binascii

from django.db import transaction
from rest_framework.exceptions import ValidationError

from care.emr.models.encounter import Encounter
from care.emr.models.file_upload import FileUpload
from care.emr.models.invoice import Invoice
from care.emr.models.scheduling.booking import TokenBooking
from care.facility.models import Facility
from care.utils.time_util import care_now

from .constants import PayerType
from .models import InsuranceRequest, Payer
from .services import create_preauth, log

MOST_OPEN = 3
MOST_BYTES = 5 * 1024 * 1024
# The first bytes say what a file is. Its name and type are only claims.
KINDS = (
    (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
    (b"%PDF-", "application/pdf", ".pdf"),
)


def hospitals(patient):
    """Those that know the patient: a visit, an appointment or a bill."""
    known = set(
        Encounter.objects.filter(patient=patient).values_list("facility", flat=True)
    )
    known |= set(
        TokenBooking.objects.filter(patient=patient).values_list(
            "token_slot__resource__facility", flat=True
        )
    )
    known |= set(
        Invoice.objects.filter(patient=patient).values_list("facility", flat=True)
    )
    return Facility.objects.filter(pk__in=known).order_by("name")


def payers(facility):
    return (
        Payer.objects.filter(facility=facility, is_active=True)
        .exclude(payer_type=PayerType.tpa.value)
        .order_by("name")
    )


def read_card(text):
    """(bytes, type, extension) of a photo or PDF sent as text."""
    try:
        content = base64.b64decode(text.partition(",")[2] or text, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValidationError("The photo could not be read. Choose it again") from error
    if len(content) > MOST_BYTES:
        raise ValidationError("The photo is too large. It can have at most 5 MB")
    for start, kind, extension in KINDS:
        if content.startswith(start):
            return content, kind, extension
    raise ValidationError("Send a photo (JPG or PNG) or a PDF")


def store_card(patient, content, kind, extension):
    file = FileUpload(
        name="Insurance card",
        internal_name=f"card{extension}",
        associating_id=str(patient.external_id),
        file_type="patient",
        file_category="identity_proof",
        meta={"mime_type": kind},
    )
    file.save()
    file.files_manager.put_object(file, content, ContentType=kind)
    file.upload_completed = True
    file.save(update_fields=["upload_completed", "modified_date"])
    return file


def send_request(patient, data):
    facility = hospitals(patient).filter(external_id=data.facility).first()
    if not facility:
        raise ValidationError("Choose a hospital you have visited or booked")
    payer = None
    if data.payer:
        payer = payers(facility).filter(external_id=data.payer).first()
        if not payer:
            raise ValidationError("Choose the insurance company again")
    elif not data.payer_name:
        raise ValidationError("Which insurance company?")
    if not data.member_number and not data.card:
        raise ValidationError("Enter the number on the card, or add its photo")
    card = data.card and read_card(data.card)
    with transaction.atomic():
        # One at a time for a patient, so the limit holds.
        type(patient).objects.select_for_update(no_key=True).only("pk").get(
            pk=patient.pk
        )
        if (
            InsuranceRequest.objects.filter(
                patient=patient, status=InsuranceRequest.NEW
            ).count()
            >= MOST_OPEN
        ):
            raise ValidationError(
                "The hospital has not answered your other requests yet"
            )
        row = InsuranceRequest(
            facility=facility,
            patient=patient,
            payer=payer,
            agreed_at=care_now(),
            relationship=data.relationship.value,
            **{
                name: getattr(data, name) or ""
                for name in (
                    "payer_name",
                    "member_number",
                    "policyholder_name",
                    "reason",
                )
            },
            valid_to=data.valid_to,
            planned_on=data.planned_on,
        )
        if card:
            row.card = store_card(patient, *card)
        row.save()
    return row


def locked(row):
    row = InsuranceRequest.objects.select_for_update(no_key=True, of=("self",)).get(
        pk=row.pk
    )
    if row.status != InsuranceRequest.NEW:
        raise ValidationError("This request was already answered")
    return row


def decide(row, status, user, reply="", policy=None):
    row.status, row.reply, row.policy = status, reply, policy
    row.decided_at = care_now()
    row.updated_by = user
    row.save()
    return row


def accept(row, data, user, make_policy):
    """`make_policy` runs the same checks as a policy that staff enter by hand."""
    with transaction.atomic():
        row = locked(row)
        policy = row.patient.insurance_policies.filter(
            facility=row.facility, external_id=data.policy
        ).first()
        if data.policy and not policy:
            raise ValidationError("Choose the policy again")
        policy = policy or make_policy(row.patient, data.new_policy)
        row = decide(row, InsuranceRequest.ACCEPTED, user, data.reply or "", policy)
        log(policy, "patient_request_accepted", user)
        if data.approval:
            create_preauth(
                row.facility,
                data.approval.with_policy(policy.external_id),
                user,
            )
    return row


def open_encounter(row):
    """The stay or visit an approval would be for."""
    return (
        Encounter.objects.filter(patient=row.patient, facility=row.facility)
        .exclude(
            status__in=(
                "completed",
                "cancelled",
                "entered_in_error",
                "discharged",
                "discontinued",
            )
        )
        .order_by("-pk")
        .first()
    )


def refuse(row, reply, user):
    with transaction.atomic():
        return decide(locked(row), InsuranceRequest.REFUSED, user, reply)


def withdraw(row):
    with transaction.atomic():
        return decide(locked(row), InsuranceRequest.WITHDRAWN, None)
