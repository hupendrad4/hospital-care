from care_insurance.models import InsuranceEvent

from .base import InsuranceTestBase, today


class TestPayersAndPolicies(InsuranceTestBase):
    def test_duplicate_payer_name_is_refused(self):
        self.payer("Sample Insurer")
        self.send("payer/", {"name": "sample insurer", "payer_type": "tpa"}, 400)

    def test_payer_edit_needs_only_the_changed_fields(self):
        payer = self.payer("Sample Insurer", code="A")
        path = f"payer/{payer['id']}/"
        updated = self.send(path, {"code": None, "is_active": False}, method="patch")
        self.assertEqual(
            (updated["name"], updated["code"], updated["is_active"]),
            ("Sample Insurer", None, False),
        )
        # The type is fixed and a required field cannot be blanked.
        updated = self.send(path, {"payer_type": "tpa"}, method="patch")
        self.assertEqual(updated["payer_type"], "insurer")
        self.send(path, {"name": None}, 400, method="patch")
        self.send("policy/", self.policy_data(payer), 400)

    def test_policy_fields_can_be_cleared_and_changes_are_logged(self):
        policy = self.policy(note="old")
        updated = self.send(
            f"policy/{policy['id']}/",
            {"note": None, "sum_insured": "7"},
            method="patch",
        )
        self.assertIsNone(updated["note"])
        self.assertEqual(updated["sum_insured"], "7.00")
        event = InsuranceEvent.objects.get(action="policy_updated")
        self.assertEqual(event.data["sum_insured"], ["500000.00", "7.00"])

    def test_policy_validation(self):
        payer, tpa = self.payer(), self.payer("Sample TPA", "tpa")
        self.send("policy/", self.policy_data(payer, valid_to=today(-200)), 400)
        self.send("policy/", self.policy_data(payer, sum_insured="-1"), 400)
        self.send("policy/", self.policy_data(payer, sum_insured="1.001"), 400)
        self.send("policy/", self.policy_data(payer, administrator=payer["id"]), 400)
        self.send("policy/", self.policy_data(tpa), 400)
        self.assertEqual(
            self.policy(payer, administrator=tpa["id"])["administrator"]["name"],
            "Sample TPA",
        )

    def test_dates_stay_ordered_on_partial_update(self):
        policy = self.policy()
        body = {"valid_to": today(-300)}
        self.send(f"policy/{policy['id']}/", body, 400, method="patch")


class TestPreauthorization(InsuranceTestBase):
    def act(self, preauth, action, data=None, code=200):
        return self.send(f"preauthorization/{preauth['id']}/{action}/", data, code)

    def approve(self, preauth, amount="50000.00", code=200):
        return self.act(
            preauth,
            "approve",
            {"approved_amount": amount, "valid_until": today(30), "reference": "PA1"},
            code,
        )

    def test_full_cycle_with_query(self):
        preauth = self.preauth()
        self.assertEqual(preauth["status"], "draft")
        self.assertEqual(self.act(preauth, "submit")["status"], "submitted")
        self.act(preauth, "query", {"note": "Send scan report"})
        self.assertEqual(
            self.act(preauth, "respond", {"note": "Sent"})["status"], "submitted"
        )
        approved = self.approve(preauth)
        self.assertEqual(approved["status"], "approved")
        self.assertEqual(
            [e["action"] for e in approved["events"]],
            ["approve", "respond", "query", "submit", "create"],
        )

    def test_partial_approval_and_limits(self):
        preauth = self.preauth()
        self.act(preauth, "submit")
        self.approve(preauth, "50000.01", 400)
        self.approve(preauth, "0", 400)
        self.assertEqual(self.approve(preauth, "30000")["status"], "partially_approved")

    def test_invalid_transitions(self):
        preauth = self.preauth()
        self.approve(preauth, code=400)
        self.act(preauth, "query", {"note": "x"}, 400)
        self.act(preauth, "submit")
        self.act(preauth, "submit", code=400)
        self.act(preauth, "reject", {"reason": "Not covered"})
        for action, body in (
            ("submit", {}),
            ("cancel", {"reason": "x"}),
            ("respond", {"note": "x"}),
        ):
            self.act(preauth, action, body, 400)

    def test_submitted_amount_cannot_be_edited(self):
        preauth = self.preauth()
        path = f"preauthorization/{preauth['id']}/"
        self.send(path, {"requested_amount": "60000"}, method="patch")
        self.act(preauth, "submit")
        self.send(path, {"requested_amount": "70000"}, 400, method="patch")
        self.assertEqual(self.fetch(path)["requested_amount"], "60000.00")

    def test_policy_must_cover_the_admission(self):
        expired = self.policy(valid_from=today(-50), valid_to=today(-10))
        self.act(self.preauth(expired), "submit", code=400)

    def test_enhancement(self):
        parent = self.preauth()
        extra = {"requested_amount": "20000", "note": "Longer stay"}
        self.act(parent, "enhance", extra, 400)
        self.act(parent, "submit")
        self.approve(parent, "40000")
        child = self.act(parent, "enhance", extra)["enhancements"][0]
        self.act(parent, "enhance", extra, 400)  # one open request at a time
        self.act(child, "submit")
        self.approve(child, "15000")
        parent = self.fetch(f"preauthorization/{parent['id']}/")
        self.assertEqual(parent["total_requested_amount"], "70000.00")
        self.assertEqual(parent["total_approved_amount"], "55000.00")
        self.act(child, "enhance", extra, 400)

    def test_expiry_is_reported(self):
        preauth = self.preauth()
        self.act(preauth, "submit")
        body = {"approved_amount": "1", "valid_until": today(-1)}
        self.act(preauth, "approve", body, 400)
        self.assertFalse(self.approve(preauth)["is_expired"])

    def test_cannot_cancel_while_claimed(self):
        policy = self.policy()
        preauth = self.preauth(policy)
        self.act(preauth, "submit")
        self.approve(preauth)
        claim = self.claim(policy=policy, preauthorization=preauth["id"])
        self.act(preauth, "cancel", {"reason": "x"}, 400)
        self.send(f"claim/{claim['id']}/cancel/", {"reason": "x"})
        self.assertEqual(
            self.act(preauth, "cancel", {"reason": "x"})["status"], "cancelled"
        )
