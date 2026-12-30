from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from care.emr.models import ChargeItem
from care.utils.tests.base import CareAPITestBase
from django.db import IntegrityError, connections, transaction
from rest_framework.test import APIClient, APITransactionTestCase

from care_bloodbank.models import Issue, Unit
from care_bloodbank.tests.base import GOOD_RETURN, BloodFixtures

ROUNDS = 3
DONE = 200


class RaceTests(BloodFixtures, APITransactionTestCase):
    """Real, separate connections, as when two people press the button together."""

    for _name in dir(CareAPITestBase):
        if _name.startswith(("create_", "attach_")) or _name == "fake":
            locals()[_name] = getattr(CareAPITestBase, _name)

    def setUp(self):
        super().setUp()
        self.build()

    def race(self, *calls):
        """Each call is (user, path, body). Returns the codes in the same order."""
        barrier = Barrier(len(calls))

        def run(call):
            user, path, body = call
            client = APIClient()
            client.force_authenticate(user=user)
            try:
                barrier.wait()
                return client.post(self.url(path), body, format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(len(calls)) as pool:
            return list(pool.map(run, calls))

    def ready(self, **fields):
        """A bag matched with two patients, and a request of each."""
        unit = self.new_unit(**fields)
        requests = []
        for name in ("One", "Two"):
            visit = self.new_visit(name)
            self.new_match(unit, self.know_group("O+", visit))
            requests.append(self.ask(visit))
        return unit, requests

    def test_one_bag_kept_for_two_patients(self):
        for _ in range(ROUNDS):
            unit, requests = self.ready()
            body = {"unit": str(unit.external_id)}
            codes = self.race(
                *[(self.tech, f"requests/{r}/reserve/", body) for r in requests * 2]
            )
            self.assertEqual(sorted(codes), [200, 409, 409, 409])
            unit.refresh_from_db()
            self.assertEqual(unit.status, "reserved")

    def test_one_bag_given_out_twice(self):
        self.price()
        unit, (request, _) = self.ready()
        self.reserve(request, unit)
        call = (self.tech, f"requests/{request}/issue/", self.issue_body(unit))
        self.assertEqual(sorted(self.race(*[call] * 4)), [200, 409, 409, 409])
        self.assertEqual(Issue.objects.count(), 1)
        self.assertEqual(ChargeItem.objects.count(), 1)

    def test_one_emergency_bag_for_two_patients(self):
        unit = self.new_unit("O-")
        visits = [self.new_visit(name) for name in ("One", "Two")]
        requests = [self.ask(visit) for visit in visits]
        body = self.issue_body(unit, emergency=self.emergency())
        codes = self.race(
            *[(self.tech, f"requests/{r}/issue/", body) for r in requests]
        )
        self.assertEqual(sorted(codes), [200, 409])
        self.assertEqual(Issue.objects.count(), 1)

    def test_more_bags_than_asked_for(self):
        sample = self.know_group("O+")
        request = self.ask()
        calls = []
        for _ in range(4):
            unit = self.new_unit()
            self.new_match(unit, sample)
            calls.append(
                (
                    self.tech,
                    f"requests/{request}/reserve/",
                    {"unit": str(unit.external_id)},
                )
            )
        self.assertEqual(sorted(self.race(*calls)), [200, 409, 409, 409])
        self.assertEqual(Unit.objects.filter(status="reserved").count(), 1)

    def test_kept_and_discarded(self):
        for _ in range(ROUNDS):
            unit, (request, _) = self.ready()
            codes = self.race(
                (
                    self.tech,
                    f"requests/{request}/reserve/",
                    {"unit": str(unit.external_id)},
                ),
                (
                    self.second,
                    f"units/{unit.external_id}/discard/",
                    {"reason": "Leaking"},
                ),
            )
            self.assertEqual(sorted(codes), [200, 409])
            unit.refresh_from_db()
            self.assertEqual(
                unit.status, "reserved" if codes[0] == DONE else "discarded"
            )

    def test_given_out_while_a_test_of_its_donation_turns_reactive(self):
        """Either it does not leave, or it left first and can never be started."""
        for _ in range(ROUNDS):
            unit, (request, _) = self.ready()
            sibling = self.new_unit()
            Unit.objects.filter(pk=sibling.pk).update(donation=unit.donation)
            self.reserve(request, unit)
            out, tested = self.race(
                (self.tech, f"requests/{request}/issue/", self.issue_body(unit)),
                (
                    self.second,
                    f"units/{sibling.external_id}/tests/",
                    {"results": {"hiv": "reactive"}, "from_label": False},
                ),
            )
            self.assertEqual(tested, 200)
            unit.refresh_from_db()
            sibling.refresh_from_db()
            self.assertEqual(sibling.status, "quarantine")
            if out == DONE:
                self.check(Issue.objects.get(unit=unit), self.nurse, 409)
            else:
                self.assertEqual((out, unit.status), (409, "quarantine"))

    def test_started_and_returned(self):
        for _ in range(ROUNDS):
            unit, (request, _) = self.ready()
            self.reserve(request, unit)
            issue = self.issue(request, unit)
            self.check(issue, self.nurse)
            self.check(issue, self.nurse2)
            path = f"issues/{issue.external_id}/"
            codes = self.race(
                (self.nurse, f"{path}start/", {}),
                (self.tech, f"{path}return/", GOOD_RETURN),
            )
            self.assertEqual(sorted(codes), [200, 409])
            unit.refresh_from_db()
            self.assertEqual(unit.status, "issued" if codes[0] == DONE else "available")

    def test_two_people_confirming_a_bag(self):
        (unit,) = self.receive()
        self.screen(unit)
        path = f"units/{unit.external_id}/confirm/"
        codes = self.race(
            (self.second, path, {"group": "O+"}), (self.third, path, {"group": "O+"})
        )
        self.assertEqual(sorted(codes), [200, 409])

    def test_confirmed_while_the_group_is_corrected(self):
        for _ in range(ROUNDS):
            (unit,) = self.receive()
            self.screen(unit)
            path = f"units/{unit.external_id}/"
            codes = self.race(
                (self.second, f"{path}confirm/", {"group": "O+"}),
                (self.third, f"{path}correct/", {"group": "A+", "reason": "Typing"}),
            )
            self.assertEqual(sorted(codes), [200, 409])
            unit.refresh_from_db()
            self.assertEqual(
                (unit.status, unit.group),
                ("available", "O+") if codes[0] == DONE else ("quarantine", "A+"),
            )

    def test_the_same_bag_number_twice(self):
        bag = self.bag_body(bag_number="SAME")
        calls = [(self.tech, "units/", self.receive_body(bag)) for _ in range(4)]
        self.assertEqual(sorted(self.race(*calls)), [200, 409, 409, 409])
        self.assertEqual(Unit.objects.count(), 1)

    def test_the_database_itself_refuses_a_second_issue(self):
        issue = self.given_out()
        issue.pk, issue.external_id = None, self.tech.external_id
        with self.assertRaises(IntegrityError), transaction.atomic():
            issue.save()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Unit.objects.update(status="reserved")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Unit.objects.update(status="discarded")
        self.assertEqual(self.now + timedelta(days=3), Unit.objects.get().expires_at)
