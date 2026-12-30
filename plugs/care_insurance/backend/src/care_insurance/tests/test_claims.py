from decimal import Decimal

from django.db import IntegrityError, transaction
from model_bakery import baker

from care.emr.models.invoice import Invoice
from care.emr.models.payment_reconciliation import PaymentReconciliation
from care_insurance.models import ClaimInvoice, ClaimSubmission, InsuranceEvent

from .base import InsuranceTestBase, today


class TestClaims(InsuranceTestBase):
    def test_draft_can_change_but_submitted_cannot(self):
        invoice = self.make_invoice()
        claim = self.claim([invoice])
        path = f"claim/{claim['id']}/"
        items = [{"invoice": str(invoice.external_id), "claimed_amount": "900"}]
        self.send(path, {"items": items}, method="patch")
        self.clear_documents(claim)
        self.act(claim, "submit", {"payer_reference": "CL-9"})
        items[0]["claimed_amount"] = "800"
        self.send(path, {"items": items}, 400, method="patch")
        self.send(path, {"claimed_amount": "1", "status": "settled"}, 400, "patch")
        current = self.fetch(path)
        self.assertEqual(current["claimed_amount"], "900.00")
        self.assertEqual(current["status"], "submitted")

    def test_draft_ignores_status_and_totals(self):
        claim = self.claim()
        self.send(
            f"claim/{claim['id']}/",
            {"status": "settled", "settled_amount": "5"},
            method="patch",
        )
        self.assertEqual(self.fetch(f"claim/{claim['id']}/")["status"], "draft")

    def test_only_issued_ordinary_invoices(self):
        policy = self.policy()
        for kwargs in (
            {"status": "draft"},
            {"status": "cancelled"},
            {"status": "balanced"},
            {"is_refund": True},
        ):
            invoice = self.make_invoice(**kwargs)
            body = {
                "policy": policy["id"],
                "items": [{"invoice": str(invoice.external_id), "claimed_amount": "1"}],
            }
            self.send("claim/", body, 400)

    def test_locked_invoice_needs_core_permission(self):
        policy, invoice = self.policy(), self.make_invoice(locked=True)
        body = {
            "policy": policy["id"],
            "items": [{"invoice": str(invoice.external_id), "claimed_amount": "1"}],
        }
        self.send("claim/", body, 403)

    def test_cannot_claim_more_than_outstanding(self):
        policy, invoice = self.policy(), self.make_invoice("1000")
        self.pay(invoice, "400")
        body = {
            "policy": policy["id"],
            "items": [
                {"invoice": str(invoice.external_id), "claimed_amount": "600.01"}
            ],
        }
        self.send("claim/", body, 400)
        body["items"][0]["claimed_amount"] = "600"
        self.send("claim/", body)

    def pay(self, invoice, amount, **kwargs):
        return baker.make(
            PaymentReconciliation,
            facility=invoice.facility,
            account=invoice.account,
            target_invoice=invoice,
            status="active",
            outcome="complete",
            is_credit_note=False,
            tendered_amount=Decimal(amount),
            returned_amount=0,
            amount=Decimal(amount),
            **kwargs,
        )

    def test_invoice_cannot_be_claimed_twice(self):
        invoice = self.make_invoice()
        policy = self.policy()
        first = self.claim([invoice], policy)
        body = {
            "policy": policy["id"],
            "items": [{"invoice": str(invoice.external_id), "claimed_amount": "1"}],
        }
        self.send("claim/", body, 400)
        self.send("claim/", {**body, "items": body["items"] * 2}, 400)
        self.act(first, "cancel", {"reason": "Wrong policy"})
        self.send("claim/", body)

    def test_database_refuses_a_second_active_claim_line(self):
        claim = self.claim()
        line = ClaimInvoice.objects.get(claim__external_id=claim["id"])
        with self.assertRaises(IntegrityError), transaction.atomic():
            ClaimInvoice.objects.create(
                claim=line.claim,
                invoice=line.invoice,
                invoice_total=1,
                claimed_amount=1,
            )

    def test_failed_create_leaves_nothing_behind(self):
        policy = self.policy()
        good, bad = self.make_invoice(), self.make_invoice(status="draft")
        items = [
            {"invoice": str(i.external_id), "claimed_amount": "1"} for i in (good, bad)
        ]
        self.send("claim/", {"policy": policy["id"], "items": items}, 400)
        self.assertEqual(self.fetch("claim/")["count"], 0)
        self.assertFalse(ClaimInvoice.objects.exists())

    def test_required_documents_gate_submission(self):
        claim = self.claim()
        self.act(claim, "submit", code=400)
        self.clear_documents(claim)
        self.act(claim, "submit")

    def test_money_split(self):
        invoices = [self.make_invoice("1000"), self.make_invoice("500.50")]
        claim = self.submitted(invoices=invoices, amounts=["900.10", "500.50"])
        self.assertIsNone(claim["patient_payable_amount"])
        claim = self.act(
            claim,
            "approve",
            self.decision(
                claim,
                ["800.05", "400.25"],
                [
                    {"amount": "150.30", "reason": "co_payment"},
                    {
                        "amount": "50.00",
                        "reason": "tariff_difference",
                        "borne_by": "hospital",
                    },
                ],
            ),
        )
        self.assertEqual(claim["status"], "partially_approved")
        self.assertEqual(claim["claimed_amount"], "1400.60")
        self.assertEqual(claim["approved_amount"], "1200.30")
        self.assertEqual(claim["deducted_amount"], "200.30")
        self.assertEqual(claim["hospital_borne_amount"], "50.00")
        # 1500.50 invoiced - 1200.30 approved - 50.00 borne by the hospital
        self.assertEqual(claim["patient_payable_amount"], "250.20")

    def test_approval_checks(self):
        claim = self.submitted()
        self.act(claim, "approve", self.decision(claim, ["1000.01"], []), 400)
        self.act(claim, "approve", self.decision(claim, ["900"], []), 400)
        wrong = [{"amount": "99", "reason": "co_payment"}]
        self.act(claim, "approve", self.decision(claim, ["900"], wrong), 400)
        zero = [{"amount": "1000", "reason": "co_payment"}]
        self.act(claim, "approve", self.decision(claim, ["0"], zero), 400)
        self.act(claim, "approve", {"items": [], "deductions": []}, 400)
        self.assertEqual(self.fetch(f"claim/{claim['id']}/")["status"], "submitted")

    def test_query_reject_resubmit_keeps_every_version(self):
        claim = self.submitted()
        self.act(claim, "query", {"note": "Need OT notes"})
        self.act(claim, "respond", {"note": "Attached"})
        self.act(claim, "reject", {"reason": "Late intimation"})
        items = [
            {"invoice": claim["items"][0]["invoice"]["id"], "claimed_amount": "750"}
        ]
        claim = self.act(claim, "resubmit", {"note": "Appeal", "items": items})
        self.assertEqual(claim["status"], "submitted")
        self.assertEqual(
            [(s["revision"], s["claimed_amount"]) for s in claim["submissions"]],
            [(3, "750.00"), (2, "1000.00"), (1, "1000.00")],
        )
        snapshot = ClaimSubmission.objects.first()
        with self.assertRaises(ValueError):
            snapshot.save()
        with self.assertRaises(ValueError):
            InsuranceEvent.objects.first().delete()

    def test_reply_can_lower_the_claim_after_the_patient_pays(self):
        invoice = self.make_invoice()
        claim = self.submitted(invoices=[invoice])
        PaymentReconciliation.objects.create(
            facility=self.facility,
            account=self.account,
            target_invoice=invoice,
            status="active",
            outcome="complete",
            amount=Decimal(200),
            tendered_amount=Decimal(200),
            returned_amount=Decimal(0),
        )
        self.act(claim, "query", {"note": "Need OT notes"})
        self.act(claim, "respond", {"note": "Attached"}, 400)
        items = [{"invoice": str(invoice.external_id), "claimed_amount": "800"}]
        claim = self.act(claim, "respond", {"note": "Attached", "items": items})
        self.assertEqual(
            (claim["status"], claim["claimed_amount"]), ("submitted", "800.00")
        )

    def test_worklists_can_be_searched(self):
        self.submitted()
        self.preauth()
        for path in ("claim/", "preauthorization/", "policy/"):
            for text, found in (("test pat", True), ("zzzz", False)):
                rows = self.fetch(path, {"search_text": text})["results"]
                self.assertEqual(bool(rows), found, (path, text))
        self.assertFalse(self.fetch("payer/", {"search_text": "zzzz"})["results"])

    def test_invalid_transitions(self):
        claim = self.claim()
        body = self.decision(claim, ["1000"])
        for action, data in (
            ("approve", body),
            ("reject", {"reason": "x"}),
            ("query", {"note": "x"}),
            ("respond", {"note": "x"}),
            ("resubmit", {"note": "x"}),
            ("settle", self.settlement("1")),
            ("revise_decision", {**body, "reason": "x"}),
        ):
            self.act(claim, action, data, 400)
        self.act(claim, "cancel", {"reason": "x"})
        self.act(claim, "submit", code=400)

    def test_core_cannot_cancel_a_claimed_invoice(self):
        invoice = self.make_invoice()
        claim = self.claim([invoice])
        url = (
            f"/api/v1/facility/{self.facility.external_id}/invoice/"
            f"{invoice.external_id}/cancel_invoice/"
        )
        body = {"reason": "cancelled"}
        self.assertEqual(self.client.post(url, body, format="json").status_code, 400)
        self.assertEqual(Invoice.objects.get(pk=invoice.pk).status, "issued")
        self.act(claim, "cancel", {"reason": "x"})
        self.assertEqual(self.client.post(url, body, format="json").status_code, 200)

    def test_eligible_invoices(self):
        claimed, free = self.make_invoice(), self.make_invoice("300")
        self.make_invoice(status="draft")
        self.pay(free, "100")
        self.claim([claimed])
        rows = self.fetch(
            "claim/eligible_invoices/", {"patient": str(self.patient.external_id)}
        )["results"]
        self.assertEqual([r["id"] for r in rows], [str(free.external_id)])
        self.assertEqual(rows[0]["outstanding_amount"], "200.00")

    def test_ageing_and_summary(self):
        claim = self.claim()
        self.clear_documents(claim)
        self.act(claim, "submit", {"submitted_on": today(1)}, 400)
        self.act(claim, "submit", {"submitted_on": today(-45)})
        self.claim()
        row = self.fetch("claim/", {"ageing": "31-60"})["results"]
        self.assertEqual([r["id"] for r in row], [claim["id"]])
        self.assertEqual(row[0]["days_outstanding"], 45)
        self.assertEqual(self.fetch("claim/", {"ageing": "0-30"})["count"], 0)
        self.client.get(self.url("claim/"), {"ageing": "nope"})
        summary = self.fetch("claim/summary/")
        bucket = next(b for b in summary["ageing"] if b["bucket"] == "31-60")
        self.assertEqual(
            (bucket["count"], bucket["outstanding_amount"]), (1, "1000.00")
        )

    def test_checklist_links_only_this_patients_files(self):
        claim = self.claim()
        document = claim["documents"][0]["id"]

        def upload(patient):
            return baker.make(
                "emr.FileUpload",
                name="Claim form",
                file_type="patient",
                associating_id=str(patient.external_id),
                upload_completed=True,
                is_archived=False,
            )

        body = {"document": document, "status": "received"}
        other = upload(self.create_patient())
        self.act(
            claim, "update_document", {**body, "file": str(other.external_id)}, 400
        )
        self.act(claim, "update_document", body, 400)
        own = upload(self.patient)
        linked = {**body, "file": str(own.external_id)}
        # The user has no clinical access to this patient's files yet.
        self.act(claim, "update_document", linked, 403)
        baker.make(
            "emr.PatientUser",
            patient=self.patient,
            user=self.user,
            role=self.create_role_with_permissions(["can_view_clinical_data"]),
        )
        claim = self.act(claim, "update_document", linked)
        self.assertEqual(claim["documents"][0]["file"]["name"], "Claim form")
        self.assertNotIn("read_signed_url", claim["documents"][0]["file"])
        # Taking the file away must not leave it marked as received.
        self.act(claim, "update_document", {**body, "file": None}, 400)


class TestSettlement(InsuranceTestBase):
    def payments(self):
        return PaymentReconciliation.objects.filter(facility=self.facility)

    def test_partial_then_full(self):
        claim = self.approved(["900"])
        claim = self.act(claim, "settle", self.settlement("400.25"))
        self.assertEqual(claim["status"], "partially_settled")
        claim = self.act(claim, "settle", self.settlement("499.75", "UTR-2"))
        self.assertEqual(claim["status"], "settled")
        self.assertEqual(claim["settled_amount"], "900.00")
        self.act(claim, "settle", self.settlement("1", "UTR-3"), 400)
        self.assertEqual(sum(p.amount for p in self.payments()), Decimal(900))
        self.assertEqual({p.issuer_type for p in self.payments()}, {"insurer"})
        self.account.refresh_from_db()
        self.assertEqual(self.account.total_paid, Decimal(900))
        self.assertEqual(self.account.total_balance, Decimal(100))

    def test_never_above_approved(self):
        claim = self.approved(["900"])
        self.act(claim, "settle", self.settlement("900.01"), 400)
        self.act(claim, "settle", self.settlement("600"))
        self.act(claim, "settle", self.settlement("300.01", "UTR-2"), 400)
        self.assertEqual(self.payments().count(), 1)

    def test_repeated_reference_is_refused(self):
        claim = self.approved()
        self.act(claim, "settle", self.settlement("100"))
        self.act(claim, "settle", self.settlement("100"), 400)
        self.assertEqual(self.payments().count(), 1)

    def test_allocation_across_invoices(self):
        invoices = [self.make_invoice("1000"), self.make_invoice("500")]
        claim = self.approved(["700", "500"], invoices=invoices)
        self.act(claim, "settle", self.settlement("900"))
        amounts = {p.target_invoice_id: p.amount for p in self.payments()}
        self.assertEqual(
            amounts, {invoices[0].id: Decimal(700), invoices[1].id: Decimal(200)}
        )

    def test_money_already_in_care_is_not_counted_twice(self):
        invoice = self.make_invoice()
        claim = self.approved(invoices=[invoice])
        # Someone recorded the insurer's cheque directly in CARE.
        TestClaims.pay(self, invoice, "1000")
        self.act(claim, "settle", self.settlement("1000"), 400)
        unposted = self.settlement("1000", post_to_care=False)
        self.act(claim, "settle", unposted, 400)  # needs an explanation
        claim = self.act(
            claim, "settle", {**unposted, "note": "Already in CARE as a payment"}
        )
        self.assertEqual(claim["status"], "settled")
        self.assertFalse(claim["settlements"][0]["posted_to_care"])
        self.assertEqual(self.payments().count(), 1)

    def test_reversal(self):
        claim = self.act(self.approved(), "settle", self.settlement("1000"))
        body = {"settlement": claim["settlements"][0]["id"], "reason": "Wrong claim"}
        claim = self.act(claim, "reverse_settlement", body)
        self.assertEqual(claim["status"], "approved")
        self.assertEqual(claim["settled_amount"], "0.00")
        self.assertEqual(self.payments().get().status, "entered_in_error")
        self.account.refresh_from_db()
        self.assertEqual(self.account.total_paid, Decimal(0))
        self.act(claim, "reverse_settlement", body, 400)
        self.act(claim, "settle", self.settlement("1000"))  # reference usable again

    def test_core_cannot_undo_a_posted_settlement(self):
        self.act(self.approved(), "settle", self.settlement("1000"))
        payment = self.payments().get()
        url = (
            f"/api/v1/facility/{self.facility.external_id}/payment_reconciliation/"
            f"{payment.external_id}/cancel_payment_reconciliation/"
        )
        response = self.client.post(url, {"reason": "cancelled"}, format="json")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(self.payments().get().status, "active")

    def test_revise_decision_can_close_a_short_paid_claim(self):
        claim = self.approved()
        claim = self.act(claim, "settle", self.settlement("950"))
        low = {**self.decision(claim, ["949"]), "reason": "Short paid"}
        self.act(claim, "revise_decision", low, 400)
        body = {**self.decision(claim, ["950"]), "reason": "Short paid"}
        claim = self.act(claim, "revise_decision", body)
        self.assertEqual(claim["status"], "settled")
        self.assertEqual(claim["patient_payable_amount"], "50.00")
        self.assertEqual(len(claim["deductions"]), 1)
        event = claim["events"][0]
        self.assertEqual(event["data"]["approved_amount"], ["1000.00", "950.00"])

    def test_settled_claim_cannot_be_cancelled_or_resubmitted(self):
        claim = self.act(self.approved(["900"]), "settle", self.settlement("1"))
        self.act(claim, "cancel", {"reason": "x"}, 400)
        self.act(claim, "resubmit", {"note": "x"}, 400)

    def test_future_payment_date_is_refused(self):
        body = self.settlement("1", payment_date=today(2))
        self.act(self.approved(), "settle", body, 400)
