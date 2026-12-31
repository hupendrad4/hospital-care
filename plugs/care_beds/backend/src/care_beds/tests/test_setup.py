from decimal import Decimal

from care.emr.models import Account, ChargeItem, FacilityLocation
from care.security.permissions.charge_item_definition import (
    ChargeItemDefinitionPermissions,
)
from care.security.permissions.facility_organization import (
    FacilityOrganizationPermissions,
)
from care.security.permissions.location import FacilityLocationPermissions
from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now

from care_beds.models import LocationCategory
from care_beds.setup import with_price
from care_beds.tests.base import EVERYTHING, BedFixtures

SET_UP = [
    *EVERYTHING,
    ChargeItemDefinitionPermissions.can_write_charge_item_definition.name,
    FacilityLocationPermissions.can_write_facility_locations.name,
    FacilityOrganizationPermissions.can_create_facility_organization.name,
    FacilityOrganizationPermissions.can_manage_facility_organization.name,
]


class SetupTestBase(BedFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()
        self.admin = self.member(SET_UP)
        self.client.force_authenticate(user=self.admin)

    def setup_data(self):
        return self.client.get(self.url("categories/")).json()

    def put(self, category, code=200, **data):
        response = self.client.put(
            self.url(f"categories/{category.external_id}/"),
            {"name": category.name, **data},
            format="json",
        )
        self.assertEqual(response.status_code, code, response.content)
        category.refresh_from_db()
        return response.json()


class PriceTests(SetupTestBase):
    def test_typed_price_reaches_the_map_and_the_next_bill_only(self):
        self.assign()
        first = ChargeItem.objects.get(encounter=self.encounter)
        self.put(
            self.category,
            charge_definition=str(self.definition.external_id),
            price=1800,
        )
        self.assertEqual(self.board()["categories"][0]["price"], "1800")
        self.definition.refresh_from_db()
        self.assertEqual(self.category.charge_definition, self.definition)
        self.assertEqual(self.definition.price_components[0]["amount"], "1800")
        other = self.new_encounter("Second", "+919000000101")
        self.assign(self.other_bed, other)
        self.assertEqual(ChargeItem.objects.get(encounter=other).total_price, 1800)
        first.refresh_from_db()
        self.assertEqual(first.total_price, 1500)
        self.assertTrue(Account.objects.filter(patient=other.patient).exists())

    def test_a_new_category_makes_its_own_price(self):
        made = self.post("categories/", {"name": "Suite", "price": "9500.50"})
        self.assertEqual(made["price"], "9500.50")
        self.assertIn(
            "Suite, per day", [p["title"] for p in self.setup_data()["prices"]]
        )

    def test_a_shared_price_is_split(self):
        twin = self.new_category("Twin", self.definition)
        self.put(twin, charge_definition=str(self.definition.external_id), price=2000)
        self.definition.refresh_from_db()
        self.assertEqual(self.definition.price_components[0]["amount"], "1500")
        self.assertNotEqual(twin.charge_definition, self.definition)

    def test_prices_need_the_price_permission(self):
        self.client.force_authenticate(user=self.nurse)
        same = str(self.definition.external_id)
        self.put(self.category, 403, charge_definition=same, price=1)
        self.definition.refresh_from_db()
        self.assertEqual(self.definition.price_components[0]["amount"], "1500")
        self.post("categories/", {"name": "Free", "price": 0}, 403)
        self.put(self.category, charge_definition=same)

    def test_first_price_does_not_bill_earlier_days(self):
        plain = self.new_category("Plain")
        before = care_now()
        self.put(plain, price=700)
        self.assertGreater(plain.charge_from, before)

    def test_wrong_amounts_are_refused(self):
        for price in (-1, "1.234", "abc"):
            self.put(self.category, 400, price=price)

    def test_tax_and_discounts_stay(self):
        tax = {"monetary_component_type": "tax", "factor": "2.5"}
        base = {"monetary_component_type": "base", "amount": "10"}
        self.assertEqual(with_price([base, tax], Decimal(20))[1:], [tax])
        inside = {
            "monetary_component_type": "surcharge",
            "code": {"code": "gst-inside"},
            "factor": "5",
        }
        self.assertEqual(
            with_price([base, inside], Decimal(2))[0]["amount"], "1.904762"
        )


class PlaceTests(SetupTestBase):
    def names(self, ward):
        return sorted(
            FacilityLocation.objects.filter(parent=ward).values_list("name", flat=True)
        )

    def test_beds_go_on_from_the_last_number(self):
        made = self.post(
            "categories/add-beds/", {"ward": str(self.ward.external_id), "count": 2}
        )
        self.assertEqual(made["beds"], ["B-3", "B-4"])
        board = {b["name"]: b for b in self.board()["beds"]}
        self.assertEqual(board["B-3"]["category"], str(self.category.external_id))

    def test_a_new_ward_with_beds_can_be_used_and_billed(self):
        made = self.post(
            "categories/add-beds/",
            {
                "ward_name": "Surgical Ward 2",
                "count": 3,
                "category": str(self.category.external_id),
            },
        )
        self.assertEqual(made["beds"], ["SW-01", "SW-02", "SW-03"])
        bed = FacilityLocation.objects.get(name="SW-02")
        self.assign(bed)
        self.assertEqual(
            ChargeItem.objects.get(encounter=self.encounter).total_price, 1500
        )

    def test_an_empty_ward_is_listed(self):
        self.post("categories/add-beds/", {"ward_name": "New Wing", "count": 0})
        self.assertIn("New Wing", [w["name"] for w in self.setup_data()["wards"]])

    def test_beds_of_another_category_in_a_ward(self):
        deluxe = self.new_category("Deluxe")
        self.post(
            "categories/add-beds/",
            {
                "ward": str(self.ward.external_id),
                "count": 1,
                "prefix": "DLX-",
                "category": str(deluxe.external_id),
            },
        )
        bed = FacilityLocation.objects.get(name="DLX-01")
        self.assertEqual(LocationCategory.objects.get(location=bed).category, deluxe)

    def test_rename(self):
        self.board()
        self.post(
            "categories/rename/",
            {"location": str(self.ward.external_id), "name": "Ward One"},
        )
        self.assertEqual(self.board()["beds"][0]["ward"]["name"], "Ward One")
        self.post(
            "categories/rename/",
            {"location": str(self.bed.external_id), "name": "b-2"},
            409,
        )

    def test_only_an_empty_bed_can_be_removed(self):
        self.assign()
        self.book(self.other_bed)
        for place in (self.bed, self.other_bed, self.ward):
            body = {"location": str(place.external_id)}
            code = 409 if place != self.bed else 400
            self.post("categories/remove/", body, code)
        self.leave()
        self.post("categories/remove/", {"location": str(self.bed.external_id)})
        self.assertEqual(self.names(self.ward), ["B-2"])
        # The bill of the patient who was in it is still there.
        self.assertEqual(ChargeItem.objects.filter(encounter=self.encounter).count(), 1)
        stay = self.client.get(self.url(f"stays/{self.encounter.external_id}/")).json()
        self.assertEqual(stay["stays"][0]["bed"], "B-1")

    def test_needs_permission_for_places(self):
        self.client.force_authenticate(user=self.nurse)
        ward = str(self.ward.external_id)
        self.post("categories/add-beds/", {"ward": ward, "count": 1}, 403)
        self.post("categories/add-beds/", {"ward_name": "X", "count": 1}, 403)
        self.post("categories/rename/", {"location": ward, "name": "Y"}, 403)
        self.post("categories/remove/", {"location": ward}, 403)
        self.assertFalse(self.setup_data()["permissions"]["places"])

    def test_wrong_input(self):
        ward = str(self.ward.external_id)
        self.post("categories/add-beds/", {"count": 1}, 400)
        self.post("categories/add-beds/", {"ward": ward, "count": 0}, 400)
        self.post("categories/add-beds/", {"ward": ward, "count": 101}, 400)
