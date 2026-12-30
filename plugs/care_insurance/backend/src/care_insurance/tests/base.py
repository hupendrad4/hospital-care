from datetime import timedelta
from decimal import Decimal

from care.emr.models import Account
from care.emr.models.invoice import Invoice
from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now
from care_insurance.models import ClaimDocument, Payer
from model_bakery import baker

READ = "can_read_insurance"
WRITE = "can_write_insurance"
DECIDE = "can_decide_insurance"
SETTLE = "can_settle_insurance"
PAYER = "can_manage_insurance_payer"
CORE_BILLING = [
    "can_read_invoice",
    "can_read_payment_reconciliation",
    "can_write_payment_reconciliation",
    "can_destroy_payment_reconciliation",
    "can_destroy_invoice",
]
ALL_PERMISSIONS = [READ, WRITE, DECIDE, SETTLE, PAYER, *CORE_BILLING]


def today(offset=0):
    return (care_now() + timedelta(days=offset)).date().isoformat()


class InsuranceFixtures:
    """Data and request helpers shared by TestCase and TransactionTestCase."""

    def build(self):
        self.owner = self.create_user()
        self.facility = self.create_facility(user=self.owner)
        self.org = self.create_facility_organization(facility=self.facility)
        self.user = self.member(ALL_PERMISSIONS)
        self.patient = self.create_patient(name="Test Patient")
        self.encounter = self.create_encounter(
            self.patient,
            self.facility,
            self.org,
            period={"start": care_now().isoformat()},
        )
        self.account = self.make_account()
        self.client.force_authenticate(self.user)

    def member(self, permissions, org=None):
        user = self.create_user()
        role = self.create_role_with_permissions(permissions)
        self.attach_role_facility_organization_user(org or self.org, user, role)
        return user

    def make_account(self, patient=None, facility=None, encounter=None):
        return Account.objects.create(
            facility=facility or self.facility,
            patient=patient or self.patient,
            name="Account",
            status="active",
            billing_status="open",
            primary_encounter=encounter,
        )

    def make_invoice(self, gross="1000", status="issued", account=None, **kwargs):
        account = account or self.account
        return Invoice.objects.create(
            facility=account.facility,
            patient=account.patient,
            account=account,
            status=status,
            total_net=Decimal(gross),
            total_gross=Decimal(gross),
            issue_date=care_now(),
            **kwargs,
        )

    def url(self, path, facility=None):
        facility = facility or self.facility
        return f"/api/care_insurance/facility/{facility.external_id}/{path}"

    def send(self, path, data=None, code=200, method="post", facility=None):
        response = getattr(self.client, method)(
            self.url(path, facility), data or {}, format="json"
        )
        self.assertEqual(response.status_code, code, response.content)
        return response.json() if response.content else None

    def fetch(self, path, data=None, code=200, facility=None):
        response = self.client.get(self.url(path, facility), data or {})
        self.assertEqual(response.status_code, code, response.content)
        return response.json()

    def payer(self, name=None, payer_type="insurer", **kw):
        name = name or f"Sample Insurer {Payer.objects.count() + 1}"
        return self.send("payer/", {"name": name, "payer_type": payer_type, **kw})

    def policy_data(self, payer=None, **kw):
        return {
            "patient": str(self.patient.external_id),
            "payer": (payer or self.payer())["id"],
            "member_number": "MEM-1",
            "relationship": "self",
            "valid_from": today(-100),
            "valid_to": today(100),
            "sum_insured": "500000.00",
            **kw,
        }

    def policy(self, payer=None, **kw):
        return self.send("policy/", self.policy_data(payer, **kw))

    def preauth(self, policy=None, **kw):
        return self.send(
            "preauthorization/",
            {
                "policy": (policy or self.policy())["id"],
                "encounter": str(self.encounter.external_id),
                "diagnosis": "Acute appendicitis",
                "procedure": "Appendicectomy",
                "requested_amount": "50000.00",
                **kw,
            },
        )

    def claim(self, invoices=None, policy=None, amounts=None, **kw):
        invoices = invoices or [self.make_invoice()]
        amounts = amounts or [str(invoice.total_gross) for invoice in invoices]
        return self.send(
            "claim/",
            {
                "policy": (policy or self.policy())["id"],
                "items": [
                    {"invoice": str(i.external_id), "claimed_amount": a}
                    for i, a in zip(invoices, amounts, strict=True)
                ],
                **kw,
            },
        )

    def clear_documents(self, claim):
        file = baker.make(
            "emr.FileUpload",
            name="Claim form",
            file_type="patient",
            associating_id=str(self.patient.external_id),
            upload_completed=True,
            is_archived=False,
        )
        ClaimDocument.objects.filter(
            external_id__in=[document["id"] for document in claim["documents"]]
        ).update(status="received", file=file)

    def act(self, claim, action, data=None, code=200):
        return self.send(f"claim/{claim['id']}/{action}/", data, code)

    def submitted(self, **kw):
        claim = self.claim(**kw)
        self.clear_documents(claim)
        return self.act(claim, "submit")

    def decision(self, claim, approved, deductions=None):
        """Approve amounts per line, explaining any shortfall as one deduction."""
        items = [
            {"invoice": item["invoice"]["id"], "approved_amount": amount}
            for item, amount in zip(claim["items"], approved, strict=True)
        ]
        short = Decimal(claim["claimed_amount"]) - sum(map(Decimal, approved))
        if deductions is None:
            deductions = (
                [{"amount": str(short), "reason": "non_payable_item"}] if short else []
            )
        return {"items": items, "deductions": deductions}

    def approved(self, amounts=None, **kw):
        claim = self.submitted(**kw)
        amounts = amounts or [item["claimed_amount"] for item in claim["items"]]
        return self.act(claim, "approve", self.decision(claim, amounts))

    def settlement(self, amount, reference="UTR-1", **kw):
        return {
            "amount": amount,
            "reference_number": reference,
            "payment_date": today(),
            "method": "ddpo",
            **kw,
        }


class InsuranceTestBase(InsuranceFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()
