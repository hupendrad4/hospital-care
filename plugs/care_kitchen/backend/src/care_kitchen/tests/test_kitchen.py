from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier

from care.emr.models import ChargeItem, Encounter, Invoice
from care.utils.tests.base import CareAPITestBase
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connections, transaction
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils.timezone import localdate
from model_bakery import baker
from rest_framework.test import APIClient, APITransactionTestCase

from care_kitchen.models import (
    DietOrder,
    DietType,
    ExtraMeal,
    MealTime,
    NothingByMouth,
    Tray,
    TrayStep,
)
from care_kitchen.tests.base import (
    CLINICAL,
    MANAGE,
    ORDER,
    UPDATE,
    VIEW,
    VISITS,
    KitchenFixtures,
    at,
    clock,
)

ROW = {
    "encounter", "name", "ward", "bed", "state", "status", "seen", "diet", "choice",
    "avoid", "instructions", "allergies", "changes", "late", "was", "hold", "wait_until", "steps",
}  # fmt: skip


class KitchenTestCase(KitchenFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()


class ListTests(KitchenTestCase):
    def test_a_patient_without_an_order_is_flagged_and_cannot_be_served(self):
        with at(9):
            row = self.row()
            self.assertEqual((row["state"], row["diet"]), ("no_diet", ""))
            self.assertIn("no diet order", str(self.mark("prepared", [row], 409)))

    def test_only_patients_who_are_admitted_now(self):
        self.admit("Outpatient", encounter_class="amb")
        self.admit("Planned", status="planned")
        self.admit("Observed", encounter_class="obsenc")
        self.admit("Emergency", encounter_class="emer")
        self.admit("Away", status="on_hold")
        with at(9):
            names = {row["name"] for row in self.listing()["rows"]}
        self.assertEqual(names, {"Asha Test", "Observed", "Emergency", "Away"})

    def test_bed_moved_between_order_and_meal(self):
        with at(9):
            self.order()
            self.assertEqual(self.row()["bed"], "A-1")
        self.put(self.visit, self.other_bed)
        with at(10):
            row = self.row()
        self.assertEqual((row["ward"], row["bed"]), ("Ward B", "B-1"))
        self.assertEqual((row["state"], row["changes"]), ("serve", []))

    def test_no_bed_yet_and_a_bed_in_a_room(self):
        self.admit("No Bed")
        room = self.location("Room 3", form="ro", mode="kind", parent=self.ward)
        self.admit("In Room", self.location("1", parent=room))
        with at(9):
            rows = self.listing()["rows"]
        self.assertEqual(
            [(r["name"], r["ward"], r["bed"]) for r in rows],
            [
                ("Asha Test", "Ward A", "A-1"),
                ("In Room", "Ward A", "Room 3, 1"),
                ("No Bed", "", ""),
            ],
        )

    def test_the_meal_shown_first_is_the_one_past_its_cutoff(self):
        for hour, name in (
            (1, "Breakfast"),
            (10, "Breakfast"),
            (11, "Lunch"),
            (23, "Dinner"),
        ):
            with at(hour):
                shown = self.send(self.cook, "get", "list/")["meal"]["name"]
            self.assertEqual(shown, name, hour)

    def test_a_past_day_shows_only_what_was_marked(self):
        other = self.admit("Not Marked")
        with at(9):
            self.order()
            self.order(visit=other)
            self.mark("prepared")
        with at(9, days=1):
            result = self.listing(day=str(localdate() - timedelta(days=1)))
        self.assertEqual([row["name"] for row in result["rows"]], ["Asha Test"])
        self.assertFalse(result["can_mark"])

    def test_someone_admitted_after_a_meal_is_not_on_it(self):
        with at(14):
            Encounter.objects.filter(pk=self.visit.pk).update(created_date=clock(14))
            self.assertIsNone(self.row(meal=self.breakfast))
            self.assertIsNotNone(self.row(meal=self.lunch))

    def test_the_number_of_queries_does_not_grow(self):
        def count():
            with CaptureQueriesContext(connections["default"]) as queries, at(9):
                self.listing()
            return len(queries)

        with at(9):
            self.order()
            self.mark("prepared")
        count()  # fills CARE's permission caches
        before = count()
        for number in range(5):
            visit = self.admit(f"P{number}", self.bed)
            with at(9):
                self.order(visit=visit)
                self.mark("prepared", [self.row(visit)])
        self.assertEqual(count(), before)


class DietOrderTests(KitchenTestCase):
    def test_a_new_order_replaces_the_old_one_and_history_stays(self):
        with at(9):
            self.order()
            self.order(self.soft, avoid="Nuts", instructions="Warm")
            row = self.row()
            seen = self.send(self.nurse, "get", f"visits/{self.visit.external_id}/")
        self.assertEqual((row["diet"], row["avoid"]), ("Soft", "Nuts"))
        self.assertEqual(seen["current"]["diet"], "Soft")
        self.assertEqual([o["diet"] for o in seen["past_orders"]], ["Normal"])

    def test_a_planned_order_waits_for_its_start(self):
        with at(9):
            self.order()
            self.order(self.soft, start=clock(15).isoformat())
            self.assertEqual(self.row()["diet"], "Normal")
            self.assertEqual(self.row(meal=self.dinner)["diet"], "Soft")
            seen = self.send(self.nurse, "get", f"visits/{self.visit.external_id}/")
            self.assertEqual(seen["current"]["diet"], "Normal")
            self.assertEqual([o["diet"] for o in seen["planned"]], ["Soft"])
            # A newer order also replaces what was planned.
            self.order(self.diet("Liquid"))
            self.assertEqual(self.row(meal=self.dinner)["diet"], "Liquid")
            seen = self.send(self.nurse, "get", f"visits/{self.visit.external_id}/")
            self.assertEqual((seen["planned"], len(seen["past_orders"])), ([], 2))

    def test_an_old_page_cannot_undo_a_colleagues_order(self):
        with at(9):
            old = self.newest()
            self.order(avoid="Peanuts")
            self.order(seen=old, code=409)
            self.assertEqual(self.row()["avoid"], "Peanuts")

    def test_the_past_cannot_be_ordered(self):
        with at(9):
            self.order(start=clock(8).isoformat(), code=400)
            self.order(start="2026-01-01T10:00:00", code=400)
            self.order(choice="anything", code=400)

    def test_nobody_can_order_for_a_patient_who_left(self):
        self.leave()
        with at(9):
            self.order(code=409)
            self.hold(code=409)
            self.ask_extra(code=409)

    def test_renaming_or_removing_a_diet_keeps_orders(self):
        with at(9):
            self.order()
            self.send(
                self.boss, "put", f"diets/{self.normal.external_id}/", {"name": "Full"}
            )
            self.send(self.boss, "delete", f"diets/{self.normal.external_id}/")
            self.assertEqual(self.row()["diet"], "Normal")
            self.order(code=404)

    def test_the_nurse_is_told_which_meals_are_past_the_cutoff(self):
        with at(10):
            self.assertEqual(self.order()["past_cutoff"], ["Breakfast"])
        with at(11, 30):
            self.assertEqual(self.order()["past_cutoff"], ["Breakfast", "Lunch"])
            self.assertTrue(self.row()["late"])
            late = self.order(self.soft, start=clock(19).isoformat())
            self.assertEqual(late["past_cutoff"], [])
            self.mark("prepared")
            self.mark("delivered")
            self.assertEqual(self.order()["past_cutoff"], ["Breakfast"])
        with at(21, 30):
            # Tomorrow's breakfast is planned the evening before.
            self.assertEqual(self.order()["past_cutoff"], ["Dinner", "Breakfast"])

    def test_an_order_in_time_is_not_late(self):
        with at(10):
            self.order()
        with at(12):
            self.assertFalse(self.row()["late"])


class NothingByMouthTests(KitchenTestCase):
    def setUp(self):
        super().setUp()
        with at(6):
            self.order()

    def state(self, meal=None):
        return self.row(meal=meal)["state"]

    def test_it_counts_from_its_first_moment_until_its_last(self):
        with at(7):
            self.hold(start=clock(13), end=clock(20))
            self.assertEqual(self.state(self.breakfast), "serve")
            # Lunch is served at the very moment it starts.
            self.assertEqual(self.state(self.lunch), "nothing_by_mouth")
            # Dinner is served at the very moment it ends.
            self.assertEqual(self.state(self.dinner), "serve")

    def test_one_minute_either_side_of_lunch(self):
        with at(7):
            self.hold(start=clock(9), end=clock(13))
            self.assertEqual(self.state(), "serve")
            old = str(NothingByMouth.objects.get().external_id)
            self.hold(start=clock(9), end=clock(13, 1), replaces=old)
            self.assertEqual(self.state(), "nothing_by_mouth")

    def test_a_tray_made_early_waits_until_the_patient_may_eat(self):
        with at(9):
            self.hold(end=clock(13))
        with at(12, 30):
            self.assertIsNotNone(self.row()["wait_until"])
            self.mark("prepared")
        with at(12, 40):
            old = self.row()
            self.assertIn("until later", str(self.mark("delivered", [old], 409)))
        with at(13):
            # The screen from before is still good.
            self.mark("delivered", [old])

    def test_open_ended_until_stopped(self):
        with at(9):
            self.hold()
            row = self.row(meal=self.dinner)
            self.assertEqual(
                (row["state"], row["hold"]["end"]), ("nothing_by_mouth", None)
            )
        with at(14):
            hold = NothingByMouth.objects.get()
            path = f"visits/{self.visit.external_id}/hold/{hold.external_id}/stop/"
            self.assertEqual(
                self.send(self.nurse, "post", path)["past_cutoff"], ["Lunch"]
            )
            self.assertEqual(self.state(self.dinner), "serve")
            self.send(self.nurse, "post", path, code=409)

    def test_a_planned_one_can_be_withdrawn(self):
        with at(9):
            self.hold(start=clock(12))
            hold = NothingByMouth.objects.get()
            path = f"visits/{self.visit.external_id}/hold/{hold.external_id}/stop/"
            self.send(self.nurse, "post", path)
            self.assertEqual(self.state(), "serve")

    def test_it_cannot_shorten_one_set_by_someone_else(self):
        with at(9):
            self.hold(start=clock(10))
            self.hold(start=clock(10), end=clock(12), code=409)
            self.hold(start=clock(9), end=clock(10))
            self.assertEqual(self.state(), "nothing_by_mouth")
        self.assertEqual(NothingByMouth.objects.count(), 2)

    def test_a_planned_one_can_be_moved_later(self):
        with at(9):
            self.hold(start=clock(12))
            old = str(NothingByMouth.objects.get().external_id)
            self.hold(start=clock(19), replaces=old)
            self.assertEqual(self.state(self.lunch), "serve")
            self.assertEqual(self.state(self.dinner), "nothing_by_mouth")
            self.hold(start=clock(21), replaces=old, code=409)

    def test_the_database_itself_refuses_two_at_once(self):
        with at(9):
            self.hold()
        with self.assertRaises(IntegrityError), transaction.atomic():
            NothingByMouth.objects.create(encounter=self.visit, start=clock(20))

    def test_begun_after_the_tray_was_made(self):
        with at(12):
            self.mark("prepared")
        with at(13, 30):
            # After the serving time, while the tray still waits.
            self.hold()
            row = self.row()
            self.assertEqual(row["state"], "nothing_by_mouth")
            self.assertEqual(row["changes"], ["nothing_by_mouth"])
            self.assertTrue(row["late"])
            self.assertIn("Nothing by mouth", str(self.mark("delivered", [row], 409)))
            self.mark("not_eaten", [row], reason="Nothing by mouth")
            self.assertEqual(self.row()["state"], "nothing_by_mouth")

    def test_wrong_times_are_refused(self):
        with at(9):
            self.hold(start=clock(12), end=clock(12), code=400)
            self.hold(start=clock(8), code=400)


class TrayTests(KitchenTestCase):
    def setUp(self):
        super().setUp()
        with at(9):
            self.order()

    def test_the_whole_way_and_who_did_it(self):
        with at(12):
            self.mark("delivered", code=409)
            self.mark("prepared")
            self.mark("prepared", code=409)
            self.mark("delivered")
            self.mark("not_eaten", code=400)
            self.mark("not_eaten", reason="Refused")
            row = self.row()
        self.assertEqual(
            [step["status"] for step in row["steps"]],
            ["prepared", "delivered", "not_eaten"],
        )
        self.assertEqual(row["steps"][-1]["reason"], "Refused")
        self.assertEqual(
            set(TrayStep.objects.values_list("created_by", flat=True)), {self.cook.pk}
        )

    def test_a_mistake_can_be_undone(self):
        with at(12):
            self.mark("prepared")
            self.mark("delivered")
            self.mark("prepared")
            self.mark("to_prepare")
            self.assertEqual(self.row()["status"], "to_prepare")
        self.assertEqual(TrayStep.objects.count(), 4)
        self.assertEqual(Tray.objects.count(), 1)

    def test_diet_changed_after_preparation(self):
        with at(12):
            self.mark("prepared")
            self.order(self.soft, avoid="Milk")
            row = self.row()
            self.assertEqual(row["changes"], ["diet"])
            self.assertEqual((row["diet"], row["was"]["diet"]), ("Soft", "Normal"))
            self.mark("delivered", [row], 409)
            self.mark("prepared", [row])
            self.assertEqual(self.row()["changes"], [])
            self.mark("delivered")

    def test_a_new_food_allergy_after_preparation(self):
        with at(12):
            self.mark("prepared")
            self.allergy("Peanut")
            self.assertEqual(self.row()["changes"], ["diet"])

    def test_a_cook_cannot_mark_a_diet_they_have_not_seen(self):
        with at(12):
            old = self.row()
            self.order(self.soft)
            self.mark("prepared", [old], 409)
        self.assertEqual(Tray.objects.count(), 0)

    def test_bed_moved_after_preparation(self):
        with at(12):
            self.mark("prepared")
            self.put(self.visit, self.other_bed)
            row = self.row()
            self.assertEqual((row["changes"], row["bed"]), (["bed"], "B-1"))
            self.assertEqual(row["was"]["bed"], "A-1")
            self.mark("delivered", [row], 409)
            self.mark("prepared", [row])
            self.mark("delivered")
            # Once served, it stays where it was served.
            self.put(self.visit, self.bed)
            self.assertEqual(self.row()["bed"], "B-1")

    def test_discharge_before_the_meal(self):
        for status in ("discharged", "completed", "cancelled"):
            self.leave(status=status)
            with at(12):
                result = self.listing()
            self.assertEqual(result["rows"], [])

    def test_discharge_after_preparation(self):
        with at(12):
            self.mark("prepared")
            self.leave()
            result = self.listing()
            row = result["rows"][0]
            self.assertEqual((row["state"], row["changes"]), ("left", ["left"]))
            self.assertEqual(row["bed"], "A-1")
            self.assertIn("left the hospital", str(self.mark("delivered", [row], 409)))
            self.mark("not_eaten", [row], reason="Went home")

    def test_a_ward_is_delivered_without_the_trays_that_changed(self):
        second, third = self.admit("Second", self.bed), self.admit("Third", self.bed)
        with at(12):
            self.order(visit=second)
            self.order(visit=third)
            self.mark("prepared", self.listing()["rows"])
            self.order(self.soft, visit=second)
            rows = self.listing()["rows"]
            result = self.mark("delivered", rows)
            self.assertEqual(result["done"], 2)
            self.assertEqual(result["skipped"], [{"name": "Second", "why": "changed"}])

    def test_only_on_the_day_itself(self):
        with at(12):
            rows = [self.row()]
            body = self.mark_body("prepared", rows)
            body["day"] = str(localdate() + timedelta(days=1))
            self.send(self.cook, "post", "trays/", body, 409)


class PrivacyTests(KitchenTestCase):
    def test_the_kitchen_gets_no_clinical_data(self):
        self.allergy("Peanut", note="secret-note")
        self.allergy("Penicillin", category="medication")
        self.allergy("Milk", clinical_status="resolved")
        self.allergy("Egg", verification_status="refuted")
        with at(9):
            self.order(avoid="Spicy")
            self.hold(start=clock(15), reason="secret-reason")
            self.mark("prepared")
            result = self.listing()
            later = self.listing(meal=self.dinner)
        row = result["rows"][0]
        self.assertEqual(set(row), ROW)
        self.assertEqual(row["allergies"], ["Peanut"])
        self.assertEqual(set(later["rows"][0]["hold"]), {"start", "end"})
        for secret in (
            "secret", "Penicillin", "Milk", "Egg", "high",
            str(self.visit.patient.external_id), "1980",
        ):  # fmt: skip
            self.assertNotIn(secret, str(result) + str(later))

    def test_the_kitchen_cannot_order_or_open_a_visit(self):
        visit = f"visits/{self.visit.external_id}/"
        with at(9):
            self.order(by=self.cook, code=403)
            self.send(self.cook, "get", visit, code=404)
            self.send(self.cook, "post", visit + "hold/", {}, 403)
            self.send(self.cook, "post", visit + "extra/", {}, 403)
            self.send(self.cook, "get", "setup/", code=403)
            # Not even with the right to list visits, which reception has.
            clerk = self.member([VIEW, UPDATE, VISITS])
            self.send(clerk, "get", visit, code=403)
            self.order(by=clerk, code=403)

    def test_allergies_only_for_those_who_may_see_them(self):
        self.allergy("Peanut", note="secret-note")
        visit = f"visits/{self.visit.external_id}/"
        seen = self.send(self.nurse, "get", visit)
        self.assertEqual(seen["allergies"], [{"name": "Peanut", "criticality": "high"}])
        dietician = self.member([ORDER, VISITS])
        self.assertIsNone(self.send(dietician, "get", visit)["allergies"])
        reader = self.member([VISITS, CLINICAL])
        self.assertTrue(self.send(reader, "get", visit)["allergies"])
        self.order(by=reader, code=403)

    def test_each_page_needs_its_permission(self):
        plain = self.member([])
        self.send(plain, "get", "config/", code=403)
        self.send(plain, "get", "list/", code=403)
        self.send(self.nurse, "get", "list/", code=403)
        for user, key in (
            (self.cook, "update"),
            (self.nurse, "order"),
            (self.boss, "manage"),
        ):
            self.assertTrue(self.send(user, "get", "config/")["permissions"][key])
        looker = self.member([VIEW])
        with at(9):
            self.order()
            body = self.mark_body("prepared", [self.row()])
            self.send(looker, "post", "trays/", body, 403)

    def test_another_hospital_is_refused(self):
        other = self.new_facility()
        stranger = self.member(
            [VIEW, UPDATE, ORDER, MANAGE, VISITS, CLINICAL],
            other.default_internal_organization,
        )
        visit = f"visits/{self.visit.external_id}/"
        for method, path in (
            ("get", "config/"), ("get", "list/"), ("get", "setup/"), ("get", visit),
            ("post", "trays/"), ("post", visit + "order/"), ("post", "diets/"),
        ):  # fmt: skip
            self.client.force_authenticate(stranger)
            response = getattr(self.client, method)(self.url(path), format="json")
            self.assertIn(response.status_code, (403, 404), path)
        # Through their own hospital, with ids of this one.
        with at(9):
            self.order()
            self.ask_extra()
            row = self.row()
            body = self.mark_body("prepared", [row])
        ours, self.facility = self.facility, other
        meal = self.meal("Lunch", 13, 11)
        diet = {"diet": str(self.normal.external_id), "choice": "egg", "seen": None}
        extra = ExtraMeal.objects.get().external_id
        price = str(self.price(facility=ours).external_id)
        own_meal = {"name": "X", "serve_time": "10:00", "cutoff_time": "09:00"}
        with at(9):
            for method, path, data in (
                ("get", f"list/?meal={self.lunch.external_id}", None),
                ("get", visit, None),
                ("post", visit + "order/", diet),
                ("post", "trays/", body),
                ("post", "trays/", {**body, "meal": str(meal.external_id)}),
                ("post", f"extras/{extra}/deliver/", {}),
                ("post", f"extras/{extra}/cancel/", {"reason": "x"}),
                ("put", f"diets/{self.normal.external_id}/", {"name": "x"}),
                ("delete", f"meals/{self.lunch.external_id}/", {}),
                ("post", "meals/", {**own_meal, "visitor_price": price}),
            ):
                self.send(stranger, method, path, data, 404)
        self.assertEqual(Tray.objects.count(), 0)


class ExtraMealTests(KitchenTestCase):
    def setUp(self):
        super().setUp()
        self.lunch.visitor_price = self.price()
        self.lunch.save()

    def step(self, extra, name, user=None, code=200, **data):
        user = user or (self.cook if name == "deliver" else self.nurse)
        return self.send(user, "post", f"extras/{extra['id']}/{name}/", data, code)

    def test_charged_on_delivery_and_cancelled_again(self):
        with at(9):
            extra = self.ask_extra(quantity=2)
            self.assertEqual(ChargeItem.objects.count(), 0)
            self.assertEqual(self.listing()["extras"][0]["bed"], "A-1")
        with at(13):
            self.step(extra, "deliver")
            self.step(extra, "deliver", code=409)
            item = ChargeItem.objects.get()
            self.assertEqual((item.total_price, item.status), (240, "billable"))
            self.assertEqual(item.encounter, self.visit)
            self.step(extra, "cancel", code=400)
            self.step(extra, "cancel", user=self.cook, code=403, reason="x")
            self.step(extra, "cancel", reason="Wrong patient")
            self.step(extra, "cancel", code=409, reason="again")
            self.assertEqual(self.listing()["extras"], [])
        item.refresh_from_db()
        self.assertEqual(item.status, "aborted")

    def test_a_final_bill_cannot_be_undone(self):
        with at(13):
            extra = self.ask_extra()
            self.step(extra, "deliver")
            item = ChargeItem.objects.get()
            invoice = baker.make(
                Invoice,
                facility=self.facility,
                patient=item.patient,
                account=item.account,
                status="issued",
                charge_items=[item.pk],
            )
            ChargeItem.objects.update(paid_invoice=invoice, status="billed")
            self.assertIn(
                "final bill", str(self.step(extra, "cancel", code=409, reason="x"))
            )
        item.refresh_from_db()
        self.assertEqual(item.status, "billed")
        self.assertEqual(ExtraMeal.objects.get().status, "delivered")

    def test_no_price_no_charge(self):
        MealTime.objects.update(visitor_price=None)
        with at(13):
            extra = self.ask_extra()
            self.step(extra, "deliver")
            self.step(extra, "cancel", reason="Not wanted")
        self.assertEqual(ChargeItem.objects.count(), 0)

    def test_never_charged_when_the_patient_has_left(self):
        with at(9):
            extra = self.ask_extra()
            self.leave()
            self.assertTrue(self.listing()["extras"][0]["left"])
            self.step(extra, "deliver", code=409)
            self.step(extra, "cancel", reason="Went home")
        self.assertEqual(ChargeItem.objects.count(), 0)

    def test_not_for_a_meal_that_is_over(self):
        with at(21):
            self.ask_extra(code=400)
            self.ask_extra(day=str(localdate() + timedelta(days=30)), code=400)


class SetupTests(KitchenTestCase):
    def test_diets_and_meals(self):
        body = {
            "name": "Tea",
            "serve_time": "16:30",
            "cutoff_time": "15:00",
            "visitor_price": str(self.price().external_id),
        }
        tea = self.send(self.boss, "post", "meals/", body)
        self.send(self.boss, "post", "meals/", body, 409)
        # A price that was retired later does not stop other changes.
        meal = MealTime.objects.get(external_id=tea["id"])
        type(meal.visitor_price).objects.update(status="retired")
        self.send(self.boss, "put", f"meals/{tea['id']}/", {**body, "name": "Snack"})
        self.send(self.boss, "post", "diets/", {"name": "  Soft "}, 409)
        self.send(self.boss, "post", "diets/", {"name": " "}, 400)
        self.send(self.boss, "delete", f"diets/{self.soft.external_id}/")
        self.send(self.boss, "post", "diets/", {"name": "Soft"})
        setup = self.send(self.boss, "get", "setup/")
        self.assertEqual([d["name"] for d in setup["diets"]], ["Normal", "Soft"])
        self.assertIsNone(setup["meals"][2]["price"])

    def test_a_hospital_with_nothing_set_up(self):
        MealTime.objects.update(deleted=True)
        self.assertEqual(self.send(self.cook, "get", "list/")["meals"], [])


class DemoTests(KitchenTestCase):
    def run_demo(self):
        out = StringIO()
        call_command(
            "load_kitchen_demo", facility=str(self.facility.external_id), stdout=out
        )
        return out.getvalue()

    @override_settings(DEBUG=False)
    def test_refused_without_debug(self):
        with self.assertRaises(CommandError):
            self.run_demo()

    @override_settings(DEBUG=True)
    def test_can_be_repeated(self):
        for number in range(8):
            self.admit(f"P{number}")
        self.assertIn("6 diets, 4 meal times, 8 new diet orders", self.run_demo())
        self.assertIn("0 new diet orders for 9", self.run_demo())
        counts = [
            model.objects.count()
            for model in (DietOrder, NothingByMouth, ExtraMeal, DietType, MealTime)
        ]
        self.assertEqual(counts, [8, 2, 1, 6, 4])


class RaceTests(KitchenFixtures, APITransactionTestCase):
    """Real, separate connections, as when two people press the button together."""

    for _name in dir(CareAPITestBase):
        if _name.startswith(("create_", "attach_")) or _name == "fake":
            locals()[_name] = getattr(CareAPITestBase, _name)

    def setUp(self):
        super().setUp()
        self.build()

    def race(self, calls):
        barrier = Barrier(len(calls))

        def run(call):
            client = APIClient()
            client.force_authenticate(user=call[0])
            try:
                barrier.wait()
                return client.post(
                    self.url(call[1]), call[2], format="json"
                ).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(len(calls)) as pool:
            return sorted(pool.map(run, calls))

    def test_two_staff_marking_at_once(self):
        others = [self.admit(f"P{n}", self.bed) for n in range(3)]
        with at(12):
            for visit in (self.visit, *others):
                self.order(visit=visit)
            for status in ("prepared", "delivered"):
                rows = self.listing()["rows"]
                calls = [
                    (self.cook, "trays/", self.mark_body(status, order))
                    for order in (rows, rows[::-1], rows, rows[::-1])
                ]
                self.assertEqual(self.race(calls), [200, 409, 409, 409])
        self.assertEqual((Tray.objects.count(), TrayStep.objects.count()), (4, 8))

    def test_a_diet_change_and_a_cook_at_once(self):
        with at(12):
            self.order()
            body = self.mark_body("prepared", [self.row()])
            change = {"diet": str(self.soft.external_id), "choice": "egg"}
            change["seen"] = self.newest()
            order = f"visits/{self.visit.external_id}/order/"
            self.race([(self.cook, "trays/", body), (self.nurse, order, change)])
            row = self.row()
        # Either the cook was refused, or the finished tray is highlighted.
        self.assertIn(
            (row["status"], row["changes"]),
            [("to_prepare", []), ("prepared", ["diet"])],
        )

    def test_one_charge_when_two_people_deliver(self):
        self.lunch.visitor_price = self.price()
        self.lunch.save()
        with at(13):
            extra = self.ask_extra()
            call = (self.cook, f"extras/{extra['id']}/deliver/", {})
            self.assertEqual(self.race([call] * 4), [200, 409, 409, 409])
        self.assertEqual(ChargeItem.objects.count(), 1)

    def test_two_nurses_stopping_food_at_once(self):
        path = f"visits/{self.visit.external_id}/hold/"
        with at(9):
            self.assertEqual(
                self.race([(self.nurse, path, {})] * 4), [200, 409, 409, 409]
            )
            self.assertEqual(self.row()["state"], "nothing_by_mouth")
        self.assertEqual(NothingByMouth.objects.filter(withdrawn=False).count(), 1)
