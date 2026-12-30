"""Fictional insurance records on top of CARE's demo fixtures."""

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Count

from care.emr.models.encounter import Encounter
from care.emr.models.file_upload import FileUpload
from care.emr.models.invoice import Invoice
from care.facility.models.facility import Facility
from care_insurance import services
from care_insurance.models import Claim, ClaimInvoice, PatientPolicy, Payer
from care_insurance.specs import (
    ApproveRequest,
    ClaimWriteSpec,
    EnhanceRequest,
    PreAuthApproveRequest,
    PreAuthWriteSpec,
    RespondRequest,
    SettleRequest,
    SubmitRequest,
    today,
)

DEMO = "insurance_demo"
# The smallest page a PDF reader will open: one blank sheet.
BLANK_PDF = b"""%PDF-1.4
1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj
2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj
3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]>>endobj
trailer<</Root 1 0 R>>
%%EOF
"""
# Invented names. None is meant to resemble a real company or scheme.
PAYERS = (
    ("DEMO-INS-1", "Demo Banyan Health Insurance (fictional)", "insurer"),
    ("DEMO-INS-2", "Demo Marigold General Insurance (fictional)", "insurer"),
    ("DEMO-TPA-1", "Demo Lantern Claims TPA (fictional)", "tpa"),
    ("DEMO-GOV-1", "Demo State Health Scheme (fictional)", "government_scheme"),
    ("DEMO-CORP-1", "Demo Tidewheel Industries (fictional)", "corporate"),
)
# How far each demo claim gets, and how many days ago it was submitted.
CLAIMS = (
    ("draft", None),
    ("submitted", 4),
    ("queried", 38),
    ("approved", 21),
    ("partially_settled", 72),
    ("settled", 55),
    ("rejected", 96),
    ("resubmitted", 110),
)


def attach_files(documents):
    """A received document must have a file, so give each a blank page."""
    for document in documents.select_related("claim__patient"):
        file = FileUpload(
            name="Demo page",
            internal_name="demo.pdf",
            file_type="patient",
            file_category="unspecified",
            associating_id=str(document.claim.patient.external_id),
            upload_completed=True,
            meta={"mime_type": "application/pdf", "demo": DEMO},
        )
        file.save()
        file.files_manager.put_object(file, BLANK_PDF, ContentType="application/pdf")
        document.status = "received"
        document.file = file
        document.note = "Demo: blank page"
        document.save()


class Command(BaseCommand):
    help = "Load fictional insurance data for local development (needs DEBUG)"

    def add_arguments(self, parser):
        parser.add_argument("--facility", help="Facility UUID (default: busiest)")

    def handle(self, *args, facility=None, **options):
        if not settings.DEBUG or settings.IS_PRODUCTION:
            raise CommandError("Demo data can only be loaded when DEBUG is on")
        self.user = get_user_model().objects.filter(username="admin").first()
        if not self.user or not self.user.is_superuser:
            raise CommandError("Run CARE's load_fixtures first (admin user missing)")
        with transaction.atomic():
            self.facility = self.find_facility(facility)
            if Payer.objects.filter(facility=self.facility, meta__demo=DEMO).exists():
                self.stdout.write("Insurance demo data is already loaded")
                return
            self.load()

    def find_facility(self, external_id):
        if external_id:
            facility = Facility.objects.filter(external_id=external_id).first()
        elif loaded := Payer.objects.filter(meta__demo=DEMO).first():
            # Claiming invoices changes which facility is busiest.
            return loaded.facility
        else:
            busiest = (
                self.claimable()
                .values("facility")
                .annotate(count=Count("id"))
                .order_by("-count", "facility")
                .first()
            )
            facility = busiest and Facility.objects.get(pk=busiest["facility"])
        if not facility:
            raise CommandError("No facility with issued invoices. Run load_fixtures")
        return facility

    def claimable(self):
        return Invoice.objects.filter(
            status="issued", is_refund=False, locked=False, total_gross__gte=100
        ).exclude(pk__in=ClaimInvoice.objects.filter(active=True).values("invoice_id"))

    def load(self):
        payers = {}
        for code, name, payer_type in PAYERS:
            payers[code] = services.save_new(
                Payer(
                    facility=self.facility,
                    code=code,
                    name=name,
                    payer_type=payer_type,
                    note="Fictional demo record",
                    meta={"demo": DEMO},
                ),
                self.user,
            )
        self.payers = list(payers.values())
        self.tpa = payers["DEMO-TPA-1"]
        self.policies = {}
        self.load_preauths()
        loaded = self.load_claims()
        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded insurance demo data in {self.facility.name}: "
                f"{len(self.payers)} payers, {len(self.policies)} policies, "
                f"{loaded} claims"
            )
        )

    def policy(self, patient):
        if patient.pk not in self.policies:
            index = len(self.policies)
            funders = [p for p in self.payers if p.payer_type != "tpa"]
            payer = funders[index % len(funders)]
            self.policies[patient.pk] = services.save_new(
                PatientPolicy(
                    facility=self.facility,
                    patient=patient,
                    payer=payer,
                    administrator=self.tpa if payer.payer_type == "insurer" else None,
                    policy_number=f"DEMO-POL-{index + 1:04d}",
                    member_number=f"DEMO-MEM-{index + 1:04d}",
                    policyholder_name=patient.name,
                    relationship="self",
                    valid_from=today() - timedelta(days=700),
                    valid_to=today() + timedelta(days=300),
                    sum_insured=Decimal(500000),
                    note="Fictional demo record",
                    meta={"demo": DEMO},
                ),
                self.user,
            )
        return self.policies[patient.pk]

    def load_preauths(self):
        encounters = (
            Encounter.objects.filter(facility=self.facility, status="in_progress")
            .select_related("patient")
            .order_by("id")[:5]
        )
        for index, encounter in enumerate(encounters):
            preauth = services.create_preauth(
                self.facility,
                PreAuthWriteSpec(
                    policy=self.policy(encounter.patient).external_id,
                    encounter=encounter.external_id,
                    diagnosis="Demo diagnosis: planned day-care procedure",
                    procedure="Demo procedure",
                    requested_amount=Decimal(40000 + index * 7500),
                ),
                self.user,
            )
            if index == 0:
                continue
            submitted = SubmitRequest(submitted_on=today() - timedelta(days=index))
            preauth = services.submit_preauth(preauth, submitted, self.user)
            if index == 1:
                services.move_preauth(
                    preauth, "query", "queried", self.user, "Demo: send the estimate"
                )
            elif index in (2, 3):
                approval = PreAuthApproveRequest(
                    approved_amount=Decimal(40000),
                    valid_until=today() + timedelta(days=15),
                    reference=f"DEMO-PA-{index}",
                )
                preauth = services.approve_preauth(preauth, approval, self.user)
                if index == 3:  # noqa: PLR2004
                    extra = EnhanceRequest(
                        requested_amount=Decimal(12000), note="Demo: longer stay"
                    )
                    services.enhance_preauth(preauth, extra, self.user)

    def load_claims(self):
        invoices = (
            self.claimable()
            .filter(facility=self.facility)
            .select_related("patient", "account__primary_encounter")
            .order_by("id")
        )
        stages = iter(CLAIMS)
        loaded = 0
        for invoice in invoices:
            due = invoice.total_gross - services.paid_on_invoice(invoice)
            if due < 100:  # noqa: PLR2004
                continue
            stage = next(stages, None)
            if stage is None:
                break
            self.load_claim(invoice, due, *stage)
            loaded += 1
        return loaded

    def load_claim(self, invoice, due, stage, days):
        item = {"invoice": invoice.external_id, "claimed_amount": due}
        claim = services.create_claim(
            self.facility,
            ClaimWriteSpec(
                policy=self.policy(invoice.patient).external_id,
                items=[item],
                note="Fictional demo claim",
            ),
            self.user,
        )
        Claim.objects.filter(pk=claim.pk).update(meta={"demo": DEMO})
        if stage == "draft":
            return
        attach_files(claim.documents.filter(required=True))
        claim = services.submit_claim(
            claim,
            SubmitRequest(submitted_on=today() - timedelta(days=days)),
            self.user,
        )
        if stage == "queried":
            services.move_claim(
                claim, "query", "queried", self.user, "Demo: send the final bill"
            )
        elif stage in ("rejected", "resubmitted"):
            claim = services.move_claim(
                claim, "reject", "rejected", self.user, "Demo: documents incomplete"
            )
            if stage == "resubmitted":
                reply = RespondRequest(note="Demo: documents completed")
                services.resend_claim(claim, "resubmit", reply, self.user)
        elif stage != "submitted":
            self.approve_and_settle(claim, item, stage)

    def approve_and_settle(self, claim, item, stage):
        deduction = Decimal(50)
        approved = item["claimed_amount"] - deduction
        claim = services.decide_claim(
            claim,
            "approve",
            ApproveRequest(
                items=[{"invoice": item["invoice"], "approved_amount": approved}],
                deductions=[{"amount": deduction, "reason": "non_payable_item"}],
                payer_reference=f"DEMO-CL-{claim.pk}",
            ),
            self.user,
        )
        if stage == "approved":
            return
        amount = approved if stage == "settled" else approved - 10
        services.settle_claim(
            claim,
            SettleRequest(
                amount=amount,
                reference_number=f"DEMO-UTR-{claim.pk}",
                payment_date=today() - timedelta(days=2),
                method="ddpo",
                note="Fictional demo settlement",
            ),
            self.user,
        )
