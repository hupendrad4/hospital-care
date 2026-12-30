import base64
from unittest.mock import patch

from care_insurance.models import InsuranceRequest, PatientPolicy, PreAuthorization
from care_insurance.tests.base import READ, InsuranceTestBase, today
from config.patient_otp_token import PatientToken

PHONE = "+919812345678"
PHOTO = base64.b64encode(b"\xff\xd8\xff photo").decode()


class RequestTests(InsuranceTestBase):
    def setUp(self):
        super().setUp()
        self.patient.phone_number = PHONE
        self.patient.save()
        self.insurer = self.payer("Sample Insurer", email="help@insurer.example")
        put = patch("care.emr.utils.file_manager.S3FilesManager.put_object")
        self.put = put.start()
        self.addCleanup(put.stop)

    def mine(self, method="get", path="", data=None, phone=PHONE, code=200):
        token = PatientToken()
        token["phone_number"] = phone
        self.client.force_authenticate(None)
        response = getattr(self.client, method)(
            f"/api/care_insurance/my/{path}",
            data or {},
            headers={"authorization": f"Bearer {token}"},
            **({} if method == "get" else {"format": "json"}),
        )
        self.client.force_authenticate(self.user)
        self.assertEqual(response.status_code, code, response.content)
        return response.json()

    def body(self, **extra):
        return {
            "patient": str(self.patient.external_id),
            "facility": str(self.facility.external_id),
            "payer": self.insurer["id"],
            "member_number": "M-9",
            "agreed": True,
            **extra,
        }

    def ask(self, code=200, phone=PHONE, **extra):
        return self.mine("post", "", self.body(**extra), phone, code)

    def look(self, **kwargs):
        return self.mine(data={"patient": str(self.patient.external_id)}, **kwargs)

    def new_policy(self, **extra):
        return {
            "payer": self.insurer["id"],
            "member_number": "M-9",
            "relationship": "self",
            "valid_from": today(-10),
            "valid_to": today(300),
            **extra,
        }

    def test_from_the_patient_to_an_approval(self):
        sent = self.ask(card=f"data:image/jpeg;base64,{PHOTO}", reason="Knee operation")
        self.assertEqual((sent["status"], sent["has_card"]), ("new", True))
        self.assertEqual(self.put.call_args.args[1], b"\xff\xd8\xff photo")
        found = self.fetch("request/", {"status": "new"})
        self.assertEqual(found["waiting"], 1)
        detail = self.fetch(f"request/{sent['id']}/")
        self.assertIn("http", detail["card_url"])
        self.assertEqual(detail["encounter"], str(self.encounter.external_id))
        self.assertFalse(PatientPolicy.objects.exists())
        path = f"request/{sent['id']}/accept/"
        body = {
            "new_policy": self.new_policy(),
            "approval": {
                "encounter": detail["encounter"],
                "diagnosis": "Secret illness",
                "requested_amount": "50000",
            },
            "reply": "We have asked your insurer",
        }
        self.send(path, body)
        self.send(path, body, 400)
        self.assertEqual(PatientPolicy.objects.count(), 1)
        preauth = PreAuthorization.objects.get()
        self.assertEqual(preauth.status, "draft")
        mine = self.look()
        self.assertEqual(mine["requests"][0]["reply"], "We have asked your insurer")
        # A draft was not sent yet.
        self.assertEqual(mine["approvals"], [])
        self.send(f"preauthorization/{preauth.external_id}/submit/")
        mine = self.look()
        self.assertEqual(mine["approvals"][0]["status"], "submitted")
        self.assertNotIn("Secret illness", str(mine))

    def test_what_to_send_to_the_insurer(self):
        policy = self.policy({"id": self.insurer["id"]})
        preauth = self.preauth(policy)
        found = self.fetch(f"preauthorization/{preauth['id']}/message/")
        self.assertEqual(found["to"], "help@insurer.example")
        for text in ("Test Patient", "MEM-1", "Acute appendicitis", "50000.00"):
            self.assertIn(text, found["text"])
        self.assertNotIn("appendicitis", found["subject"])
        self.client.force_authenticate(self.member([READ]))
        self.fetch(f"preauthorization/{preauth['id']}/message/", code=403)

    def test_a_refused_and_a_withdrawn_request(self):
        first, second = self.ask(), self.ask()
        self.send(f"request/{first['id']}/refuse/", {"reply": ""}, 400)
        self.send(f"request/{first['id']}/refuse/", {"reply": "The card has expired"})
        self.mine("post", f"{second['id']}/withdraw/")
        self.send(
            f"request/{second['id']}/accept/", {"new_policy": self.new_policy()}, 400
        )
        self.assertEqual(
            [row["status"] for row in self.look()["requests"]], ["withdrawn", "refused"]
        )

    def test_a_policy_the_hospital_already_has(self):
        policy = self.policy({"id": self.insurer["id"]})
        sent = self.ask()
        self.send(f"request/{sent['id']}/accept/", {"policy": policy["id"]})
        self.assertEqual(PatientPolicy.objects.count(), 1)

    def test_a_wrong_policy_leaves_the_request_open(self):
        sent = self.ask()
        path = f"request/{sent['id']}/accept/"
        self.send(path, {}, 400)
        self.send(path, {"new_policy": self.new_policy(valid_to=today(-20))}, 400)
        self.assertEqual(InsuranceRequest.objects.get().status, "new")
        self.assertFalse(PatientPolicy.objects.exists())

    def test_what_a_request_needs(self):
        for wrong in (
            {"agreed": False},
            {"payer": None},
            {"member_number": ""},
            {"card": "not a photo"},
            {"card": base64.b64encode(b"<html>").decode()},
            {"facility": str(self.create_facility(user=self.owner).external_id)},
            {"status": "accepted"},
        ):
            self.ask(code=400, **wrong)
        self.ask(payer=None, payer_name="Other Insurer")
        self.ask()
        self.ask()
        self.ask(code=400)

    def test_only_the_own_phone_number(self):
        sent = self.ask()
        other = "+919800000000"
        self.look(phone=other, code=404)
        self.ask(phone=other, code=404)
        self.mine("post", f"{sent['id']}/withdraw/", phone=other, code=404)
        self.client.force_authenticate(None)
        self.assertIn(
            self.client.get("/api/care_insurance/my/").status_code, (401, 403)
        )

    def test_staff_permissions(self):
        sent = self.ask()
        self.client.force_authenticate(self.member([READ]))
        self.fetch(f"request/{sent['id']}/")
        self.send(f"request/{sent['id']}/refuse/", {"reply": "No"}, 403)
        self.client.force_authenticate(self.member([]))
        self.fetch("request/", code=403)
        self.fetch(f"request/{sent['id']}/", code=403)
