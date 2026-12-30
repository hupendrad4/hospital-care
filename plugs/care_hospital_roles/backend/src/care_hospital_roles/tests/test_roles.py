"""Every denial below sends the request that succeeds for the right role, so only access can refuse it."""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from model_bakery import baker

from care.emr.models import Encounter, FacilityLocation, FacilityLocationOrganization
from care.emr.models.organization import FacilityOrganizationUser
from care.emr.models.payment_reconciliation import PaymentReconciliation
from care.security.models import PermissionModel, RoleModel, RolePermission
from care.security.roles.role import FACILITY_ADMIN_ROLE, STAFF_ROLE
from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now
from care_hospital_roles.roles import ROLES
from care_insurance.tests.base import InsuranceFixtures

EVERYONE = {role.name for role in ROLES}


def apply(**options):
    out = StringIO()
    call_command("apply_hospital_roles", stdout=out, **options)
    return out.getvalue()


def slugs(name):
    return set(
        RolePermission.objects.filter(role__name=name).values_list(
            "permission__slug", flat=True
        )
    )


class RolesTestBase(InsuranceFixtures, CareAPITestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        call_command("sync_permissions_roles", stdout=StringIO())
        apply()

    def setUp(self):
        super().setUp()
        self.build()
        self.people = {name: self.person(name) for name in EVERYONE}

    def person(self, *names, facility=None):
        """Add one new person, with each role in a department of its own."""
        user = self.create_user()
        for name in names:
            org = self.org
            if facility or len(names) > 1:
                org = self.create_facility_organization(
                    facility=facility or self.facility
                )
            self.attach_role_facility_organization_user(
                org, user, RoleModel.objects.get(name=name)
            )
        return user

    def call(self, user, method, url, data=None):
        self.client.force_authenticate(user)
        kwargs = {} if method == "get" else {"format": "json"}
        return getattr(self.client, method)(url, data or {}, **kwargs)

    def only(self, allowed, method, url, data=None):
        """`data` may be a function, for requests that cannot be sent twice."""
        make = data if callable(data) else lambda: data
        for name in sorted(EVERYONE, key=lambda n: n in allowed):
            response = self.call(self.people[name], method, url, make())
            with self.subTest(role=name, url=url):
                if name in allowed:
                    self.assertIn(response.status_code, (200, 201), response.content)
                else:
                    self.assertEqual(response.status_code, 403, response.content)

    def nobody_new(self, control, method, url, data=None):
        """All new roles are refused, and `control` proves the request itself is good."""
        self.only(set(), method, url, data)
        response = self.call(self.person(control), method, url, data)
        self.assertIn(response.status_code, (200, 201), (control, response.content))


class TestApply(RolesTestBase):
    def test_roles_have_exactly_the_listed_permissions(self):
        for role in ROLES:
            self.assertEqual(slugs(role.name), set(role.permissions))
            saved = RoleModel.objects.get(name=role.name)
            self.assertFalse(saved.is_system)
            self.assertEqual(saved.contexts, ["FACILITY"])

    def test_repeating_changes_nothing(self):
        before = RolePermission.objects.count(), RoleModel.objects.count()
        self.assertIn("Receptionist: checked, 0 added", apply())
        self.assertEqual(
            before, (RolePermission.objects.count(), RoleModel.objects.count())
        )

    def test_survives_cares_own_sync(self):
        built_in = slugs(STAFF_ROLE.name)
        call_command("sync_permissions_roles", stdout=StringIO())
        self.test_roles_have_exactly_the_listed_permissions()
        self.assertEqual(slugs(STAFF_ROLE.name), built_in)

    def test_repairs_a_lost_permission(self):
        RolePermission.objects.filter(
            role__name="Accounts", permission__slug="can_settle_insurance"
        ).delete()
        self.assertIn("Accounts: checked, 1 added", apply())
        self.assertIn("can_settle_insurance", slugs("Accounts"))

    def test_keeps_an_administrators_addition_unless_reset(self):
        RolePermission.objects.create(
            role=RoleModel.objects.get(name="Billing"),
            permission=PermissionModel.objects.get(slug="can_cancel_charge_item"),
        )
        self.assertIn("1 extra kept", apply())
        self.assertIn("can_cancel_charge_item", slugs("Billing"))
        self.assertIn("1 extra removed", apply(reset=True))
        self.assertNotIn("can_cancel_charge_item", slugs("Billing"))

    def test_refuses_when_a_permission_is_unknown(self):
        PermissionModel.objects.filter(slug="can_settle_insurance").delete()
        RolePermission.objects.filter(role__name="Billing").delete()
        with self.assertRaisesMessage(CommandError, "can_settle_insurance"):
            apply()
        self.assertEqual(slugs("Billing"), set())

    def test_never_takes_over_a_built_in_role(self):
        RoleModel.objects.filter(name="Billing").update(is_system=True)
        with self.assertRaisesMessage(CommandError, "built-in role named Billing"):
            apply()

    def test_conflicting_duties_are_split(self):
        def holders(slug):
            return {role.name for role in ROLES if slug in role.permissions}

        self.assertEqual(holders("can_write_insurance"), {"Insurance Desk"})
        self.assertEqual(holders("can_decide_insurance"), {"Insurance Desk"})
        self.assertEqual(holders("can_settle_insurance"), {"Accounts"})
        self.assertEqual(
            holders("can_write_payment_reconciliation"), {"Billing", "Accounts"}
        )
        for slug in (
            "can_view_clinical_data",
            "can_write_service_request",
            "can_read_encounter_clinical_data",
            "can_view_questionnaire_responses",
            "can_update_facility",
            "can_destroy_payment_reconciliation",
            "can_destroy_invoice",
            "can_manage_facility_organization_users",
            "can_create_user",
            "can_write_encounter",
        ):
            self.assertEqual(holders(slug), set(), slug)
        self.assertEqual(holders("can_read_diagnostic_report"), {"Lab Technician"})


class TestAssigning(RolesTestBase):
    def assign(self, by, org, user, role):
        url = reverse(
            "facility-organization-users-list",
            kwargs={
                "facility_external_id": self.facility.external_id,
                "facility_organizations_external_id": org.external_id,
            },
        )
        return self.call(
            by, "post", url, {"user": str(user.external_id), "role": str(role)}
        )

    def role_id(self, name):
        return RoleModel.objects.get(name=name).external_id

    def setUp(self):
        super().setUp()
        self.root = self.facility.default_internal_organization
        self.root = self.root or self.create_facility_organization(
            facility=self.facility, org_type="root"
        )
        self.admin = self.create_user()
        self.attach_role_facility_organization_user(
            self.root,
            self.admin,
            RoleModel.objects.get(name=FACILITY_ADMIN_ROLE.name),
        )

    def dept(self):
        return self.create_facility_organization(facility=self.facility)

    def test_facility_admin_can_give_every_role(self):
        for role in ROLES:
            r = self.assign(
                self.admin, self.dept(), self.create_user(), self.role_id(role.name)
            )
            self.assertIn(r.status_code, (200, 201), (role.name, r.content))

    def test_new_roles_cannot_give_roles(self):
        for name, user in self.people.items():
            r = self.assign(user, self.org, self.create_user(), self.role_id(name))
            self.assertEqual(r.status_code, 403, (name, r.content))

    def test_two_roles_need_two_departments(self):
        user, front = self.create_user(), self.dept()
        first = self.assign(self.admin, front, user, self.role_id("Receptionist"))
        self.assertIn(first.status_code, (200, 201), first.content)
        same = self.assign(self.admin, front, user, self.role_id("Billing"))
        self.assertEqual(same.status_code, 400, same.content)
        other = self.assign(self.admin, self.dept(), user, self.role_id("Billing"))
        self.assertIn(other.status_code, (200, 201), other.content)
        self.assertEqual(FacilityOrganizationUser.objects.filter(user=user).count(), 2)

    def test_no_second_role_below_or_above_the_first(self):
        """So someone doing two top-level jobs needs one role that covers both."""
        below = self.create_facility_organization(
            facility=self.facility, parent=self.root
        )
        for first, second in ((self.root, below), (below, self.root)):
            user = self.create_user()
            r = self.assign(self.admin, first, user, self.role_id("Receptionist"))
            self.assertIn(r.status_code, (200, 201), r.content)
            r = self.assign(self.admin, second, user, self.role_id("Billing"))
            self.assertEqual(r.status_code, 400, r.content)


class TestJobs(RolesTestBase):
    def test_register_a_patient(self):
        geo = self.create_organization(org_type="govt")
        data = {
            "name": "New Patient",
            "gender": "female",
            "address": "1 Road",
            "permanent_address": "1 Road",
            "pincode": 682001,
            "blood_group": "O_positive",
            "phone_number": "+919876543210",
            "emergency_phone_number": "+919876543211",
            "geo_organization": str(geo.external_id),
            "age": 30,
        }
        self.only({"Receptionist"}, "post", reverse("patient-list"), data)

    def test_admit_but_not_discharge(self):
        self.org.org_type = "root"
        self.org.save()
        data = {
            "status": "in_progress",
            "encounter_class": "imp",
            "priority": "routine",
            "period": {"start": care_now().isoformat()},
            "patient": str(self.patient.external_id),
            "facility": str(self.facility.external_id),
            "organizations": [str(self.org.external_id)],
        }
        self.only({"Receptionist"}, "post", reverse("encounter-list"), data)
        desk = self.people["Receptionist"]
        made = Encounter.objects.latest("id")
        url = reverse("encounter-detail", kwargs={"external_id": made.external_id})
        self.assertEqual(self.call(desk, "get", url).status_code, 200)
        for status in ("discharged", "completed"):
            change = {**data, "status": status}
            self.assertEqual(self.call(desk, "put", url, change).status_code, 403)
        doctor = self.person("Doctor")
        done = self.call(doctor, "put", url, {**data, "status": "discharged"})
        self.assertEqual(done.status_code, 200, done.content)

    def payment(self, **kw):
        return {
            "account": str(self.account.external_id),
            "target_invoice": str(self.make_invoice().external_id),
            "reconciliation_type": "payment",
            "status": "active",
            "kind": "deposit",
            "issuer_type": "patient",
            "outcome": "complete",
            "payment_datetime": care_now().isoformat(),
            "method": "cash",
            "tendered_amount": "100.00",
            "returned_amount": "0.00",
            "amount": "100.00",
            "is_credit_note": False,
            **kw,
        }

    def facility_url(self, path):
        return f"/api/v1/facility/{self.facility.external_id}/{path}/"

    def test_take_a_payment(self):
        url = self.facility_url("payment_reconciliation")
        self.only({"Billing", "Accounts"}, "post", url, self.payment)

    def test_old_payment_cannot_be_cancelled(self):
        """Voiding a payment after the free period stays with the facility administrator."""
        url = self.facility_url("payment_reconciliation")
        made = self.call(self.people["Billing"], "post", url, self.payment()).json()
        PaymentReconciliation.objects.filter(external_id=made["id"]).update(
            created_date=care_now() - timedelta(days=2)
        )
        self.nobody_new(
            "Facility Admin",
            "post",
            f"{url}{made['id']}/cancel_payment_reconciliation/",
            {"reason": "cancelled"},
        )

    def test_read_money(self):
        self.only(
            {"Billing", "Accounts"}, "get", self.facility_url("payment_reconciliation")
        )
        self.only(
            {"Billing", "Accounts", "Insurance Desk"},
            "get",
            self.facility_url("invoice"),
        )

    def test_insurance_duties(self):
        read = {"Insurance Desk", "Accounts"}
        self.only(read, "get", self.url("claim/"))
        self.only(read, "get", self.url("claim/summary/"))
        self.client.force_authenticate(self.user)
        payer = self.payer()
        self.only(
            {"Insurance Desk"}, "post", self.url("policy/"), self.policy_data(payer)
        )
        new_payer = {"name": "X", "payer_type": "insurer"}
        self.nobody_new("Facility Admin", "post", self.url("payer/"), new_payer)

    def test_one_claim_needs_two_people(self):
        payer = self.payer()
        self.client.force_authenticate(self.people["Insurance Desk"])
        claim = self.claim(policy=self.policy(payer))
        self.clear_documents(claim)
        claim = self.act(claim, "submit")
        url = self.url(f"claim/{claim['id']}/")
        decision = self.decision(claim, ["1000.00"])
        self.only({"Insurance Desk"}, "post", f"{url}approve/", decision)
        self.only({"Accounts"}, "post", f"{url}settle/", self.settlement("1000.00"))
        self.client.force_authenticate(self.people["Accounts"])
        self.assertEqual(self.fetch(f"claim/{claim['id']}/")["status"], "settled")

    def lab_order(self):
        return self.create_service_request(
            title="Blood count",
            patient=self.patient,
            facility=self.facility,
            encounter=self.encounter,
            status="active",
            intent="order",
            priority="routine",
            category="laboratory",
        )

    def test_enter_a_lab_report(self):
        data = {
            "status": "final",
            "category": {
                "display": "Laboratory",
                "code": "LAB",
                "system": "http://terminology.hl7.org/CodeSystem/v2-0074",
            },
            "service_request": str(self.lab_order().external_id),
        }
        url = reverse(
            "diagnostic_report-list",
            kwargs={"patient_external_id": self.patient.external_id},
        )
        self.only({"Lab Technician"}, "post", url, data)

    def test_read_a_lab_order(self):
        order = self.lab_order()
        self.only(
            {"Lab Technician"},
            "get",
            self.facility_url(f"service_request/{order.external_id}"),
        )

    def test_request_stock(self):
        store = baker.make(FacilityLocation, facility=self.facility)
        FacilityLocationOrganization.objects.create(
            location=store, organization=self.org
        )
        order = baker.make(
            "emr.RequestOrder",
            name="Order",
            supplier=self.create_organization(),
            destination=store,
        )
        item = baker.make(
            "emr.ProductKnowledge",
            facility=self.facility,
            slug=f"f-{self.facility.external_id}-gloves",
        )
        data = {
            "status": "active",
            "quantity": 5,
            "item": str(item.external_id),
            "order": str(order.external_id),
        }
        self.only({"Store Manager"}, "post", reverse("supply_request-list"), data)


class TestPrivacy(RolesTestBase):
    def test_nobody_new_reads_clinical_records(self):
        patient = f"/api/v1/patient/{self.patient.external_id}"
        encounter = {"encounter": str(self.encounter.external_id)}
        for path in (
            "allergy_intolerance",
            "symptom",
            "diagnosis",
            "medication/request",
            "medication/statement",
            "observation",
            "questionnaire_response",
        ):
            self.nobody_new("Doctor", "get", f"{patient}/{path}/", encounter)

    def test_other_hospital_is_closed(self):
        other = self.create_facility(user=self.owner)
        visitors = {n: self.person(n, facility=other) for n in EVERYONE}
        for name, path in (
            ("Billing", "invoice"),
            ("Accounts", "payment_reconciliation"),
            ("Insurance Desk", "invoice"),
        ):
            url = f"/api/v1/facility/{self.facility.external_id}/{path}/"
            r = self.call(visitors[name], "get", url)
            self.assertEqual(r.status_code, 403, (name, r.content))
        for name in ("Insurance Desk", "Accounts"):
            r = self.call(visitors[name], "get", self.url("claim/"))
            self.assertEqual(r.status_code, 403, (name, r.content))

    def test_hospital_details_cannot_be_changed(self):
        geo = self.create_organization(org_type="govt")
        root = self.facility.default_internal_organization
        root = root or self.create_facility_organization(
            facility=self.facility, org_type="root"
        )
        admin = self.create_user()
        self.attach_role_facility_organization_user(
            root, admin, RoleModel.objects.get(name=FACILITY_ADMIN_ROLE.name)
        )
        for user in self.people.values():
            FacilityOrganizationUser.objects.filter(user=user).update(organization=root)
        data = {
            "name": "Changed",
            "description": "Changed",
            "pincode": 682001,
            "address": "1 Road",
            "phone_number": "+919876543210",
            "facility_type": "Private Hospital",
            "geo_organization": str(geo.external_id),
            "features": [],
            "is_public": False,
        }
        url = f"/api/v1/facility/{self.facility.external_id}/"
        self.only(set(), "put", url, data)
        response = self.call(admin, "put", url, data)
        self.assertEqual(response.status_code, 200, response.content)


class TestPlacement(RolesTestBase):
    """Some CARE rules look at the department a role was given in. These pin down which."""

    def setUp(self):
        super().setUp()
        self.root = self.create_facility_organization(
            facility=self.facility, org_type="root"
        )
        self.facility.default_internal_organization = self.root
        self.facility.save()

    def placed(self, name, org):
        user = self.create_user()
        self.attach_role_facility_organization_user(
            org, user, RoleModel.objects.get(name=name)
        )
        return user

    def test_receptionist_queues_a_doctor_only_from_the_top_or_their_department(self):
        doctor = self.create_user()
        clinic = self.create_facility_organization(
            facility=self.facility, parent=self.root
        )
        front = self.create_facility_organization(
            facility=self.facility, parent=self.root
        )
        self.attach_role_facility_organization_user(
            clinic, doctor, RoleModel.objects.get(name="Doctor")
        )
        resource = baker.make(
            "emr.SchedulableResource",
            facility=self.facility,
            user=doctor,
            resource_type="practitioner",
        )
        queue = baker.make(
            "emr.TokenQueue",
            facility=self.facility,
            resource=resource,
            date=care_now().date(),
        )
        category = baker.make(
            "emr.TokenCategory", facility=self.facility, resource_type="practitioner"
        )
        url = (
            f"/api/v1/facility/{self.facility.external_id}"
            f"/token/queue/{queue.external_id}/token/"
        )
        data = {
            "patient": str(self.patient.external_id),
            "category": str(category.external_id),
            "note": "",
        }
        for org, expected in ((front, 403), (clinic, 200), (self.root, 200)):
            user = self.placed("Receptionist", org)
            response = self.call(user, "post", url, data)
            self.assertEqual(response.status_code, expected, response.content)

    def test_payment_locations_are_listed_only_from_the_top(self):
        """The payment screen requires a location, so an empty list blocks the job."""
        hall = baker.make(FacilityLocation, facility=self.facility)
        FacilityLocationOrganization.objects.create(
            location=hall, organization=self.root
        )
        url = f"/api/v1/facility/{self.facility.external_id}/location/"
        for role in ("Billing", "Accounts"):
            for org, expected in ((self.org, 0), (self.root, 1)):
                response = self.call(self.placed(role, org), "get", url)
                self.assertEqual(response.json()["count"], expected, role)

    def test_store_manager_adds_a_batch_only_from_the_top(self):
        slug = f"f-{self.facility.external_id}-gloves"
        baker.make("emr.ProductKnowledge", facility=self.facility, slug=slug)
        url = f"/api/v1/facility/{self.facility.external_id}/product/"
        data = {
            "status": "active",
            "product_knowledge": slug,
            "batch": {"lot_number": "LOT-1"},
            "extensions": {},
        }
        for org, expected in ((self.org, 403), (self.root, 200)):
            user = self.placed("Store Manager", org)
            response = self.call(user, "post", url, data)
            self.assertEqual(response.status_code, expected, response.content)


class TestTwoRoles(RolesTestBase):
    def test_access_adds_up_and_stops_there(self):
        user = self.person("Receptionist", "Billing")
        base = f"/api/v1/facility/{self.facility.external_id}"
        self.assertEqual(
            self.call(user, "get", f"{base}/payment_reconciliation/").status_code, 200
        )
        self.assertEqual(self.call(user, "get", self.url("claim/")).status_code, 403)
