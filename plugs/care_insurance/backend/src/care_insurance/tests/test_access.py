from .base import ALL_PERMISSIONS, READ, WRITE, InsuranceTestBase


class TestAccess(InsuranceTestBase):
    def login(self, *permissions):
        self.client.force_authenticate(self.member(list(permissions)))

    def test_anonymous_is_refused(self):
        self.client.force_authenticate(None)
        self.assertIn(self.client.get(self.url("claim/")).status_code, (401, 403))

    def test_every_list_needs_read(self):
        self.login("can_read_invoice")
        for path in ("payer/", "policy/", "preauthorization/", "claim/"):
            self.fetch(path, code=403)
        self.fetch("claim/summary/", code=403)

    def test_reader_cannot_write(self):
        policy, invoice = self.policy(), self.make_invoice()
        self.login(READ, "can_read_invoice")
        self.fetch("claim/")
        self.send("payer/", {"name": "X", "payer_type": "insurer"}, 403)
        self.send("policy/", self.policy_data({"id": policy["payer"]["id"]}), 403)
        self.send(
            "claim/",
            {
                "policy": policy["id"],
                "items": [{"invoice": str(invoice.external_id), "claimed_amount": "1"}],
            },
            403,
        )

    def test_writer_cannot_decide_or_settle(self):
        claim = self.submitted()
        body = self.decision(claim, ["1000"])
        self.login(READ, WRITE)
        self.act(claim, "approve", body, 403)
        self.act(claim, "reject", {"reason": "no"}, 403)
        self.act(claim, "settle", self.settlement("1"), 403)

    def test_claim_needs_core_invoice_permission(self):
        policy, invoice = self.policy(), self.make_invoice()
        self.login(READ, WRITE)
        self.send(
            "claim/",
            {
                "policy": policy["id"],
                "items": [{"invoice": str(invoice.external_id), "claimed_amount": "1"}],
            },
            403,
        )
        self.fetch(
            "claim/eligible_invoices/",
            {"patient": str(self.patient.external_id)},
            403,
        )

    def test_settlement_needs_core_payment_permission(self):
        claim = self.approved()
        self.login(READ, "can_settle_insurance")
        self.act(claim, "settle", self.settlement("10"), 403)

    def test_reversal_needs_core_destroy_permission(self):
        claim = self.act(self.approved(), "settle", self.settlement("10"))
        self.login(
            *[p for p in ALL_PERMISSIONS if p != "can_destroy_payment_reconciliation"]
        )
        body = {"settlement": claim["settlements"][0]["id"], "reason": "typo"}
        self.act(claim, "reverse_settlement", body, 403)

    def test_other_facility_cannot_see_or_touch(self):
        claim, preauth, policy = self.submitted(), self.preauth(), self.policy()
        other = self.create_facility(user=self.owner)
        org = self.create_facility_organization(facility=other)
        self.client.force_authenticate(self.member(ALL_PERMISSIONS, org))
        # The right facility in the URL: no role there.
        self.fetch(f"claim/{claim['id']}/", code=403)
        # Their own facility in the URL: the record does not exist there.
        for path in (
            f"claim/{claim['id']}/",
            f"preauthorization/{preauth['id']}/",
            f"policy/{policy['id']}/",
            f"payer/{policy['payer']['id']}/",
        ):
            self.fetch(path, code=404, facility=other)
        self.send(f"claim/{claim['id']}/reject/", {"reason": "x"}, 404, facility=other)
        self.assertEqual(self.fetch("claim/", facility=other)["count"], 0)

    def test_foreign_ids_in_the_body_are_refused(self):
        other = self.create_facility(user=self.owner)
        org = self.create_facility_organization(facility=other)
        policy = self.policy()
        account = self.make_account(facility=other)
        foreign_invoice = self.make_invoice(account=account)
        self.send(
            "claim/",
            {
                "policy": policy["id"],
                "items": [
                    {
                        "invoice": str(foreign_invoice.external_id),
                        "claimed_amount": "1",
                    }
                ],
            },
            404,
        )
        encounter = self.create_encounter(self.patient, other, org)
        self.send(
            "preauthorization/",
            {
                "policy": policy["id"],
                "encounter": str(encounter.external_id),
                "diagnosis": "x",
                "requested_amount": "1",
            },
            404,
        )
        self.client.force_authenticate(self.member(ALL_PERMISSIONS, org))
        body = self.policy_data({"id": policy["payer"]["id"]})
        self.send("policy/", body, 404, facility=other)

    def test_policy_for_unrelated_patient_is_refused(self):
        stranger = self.create_patient()
        body = self.policy_data(patient=str(stranger.external_id))
        self.send("policy/", body, 403)

    def test_invoice_of_another_patient_is_refused(self):
        account = self.make_account(patient=self.create_patient())
        invoice = self.make_invoice(account=account)
        self.send(
            "claim/",
            {
                "policy": self.policy()["id"],
                "items": [{"invoice": str(invoice.external_id), "claimed_amount": "1"}],
            },
            400,
        )

    def test_config_reports_the_callers_permissions(self):
        self.login(READ)
        permissions = self.fetch("config/")["permissions"]
        self.assertTrue(permissions["read"])
        self.assertFalse(permissions["settle"])
