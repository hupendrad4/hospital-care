"""Every patient group with every bag group, for every kind of blood: 5 x 8 x 8.

The grids are typed here by hand from the sources, never taken from the code.
Columns are the bag, rows are the patient, Y means it may be given.
"""

from types import SimpleNamespace

from care.utils.tests.base import CareAPITestBase
from django.db import transaction
from django.test import SimpleTestCase

from care_bloodbank.bank import Bank, Conflict
from care_bloodbank.compat import Finding, emergency_may_pass, group_findings
from care_bloodbank.models import BloodRequest
from care_bloodbank.tests.base import BloodFixtures

COLUMNS = ("O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+")
# NIB 2022, "Compatible blood groups for PRBC transfusion".
RED_CELLS = {
    "O-": "Y.......",
    "O+": "YY......",
    "A-": "Y.Y.....",
    "A+": "YYYY....",
    "B-": "Y...Y...",
    "B+": "YY..YY..",
    "AB-": "Y.Y.Y.Y.",
    "AB+": "YYYYYYYY",
}
# NIB 2022: only the patient's own ABO group. NBTC 2022, 8.12.1: Rh.
WHOLE_BLOOD = {
    "O-": "Y.......",
    "O+": "YY......",
    "A-": "..Y.....",
    "A+": "..YY....",
    "B-": "....Y...",
    "B+": "....YY..",
    "AB-": "......Y.",
    "AB+": "......YY",
}
# DGHS 2025, "ABO Matching Table", plasma or platelet units.
PLASMA = {
    "O-": "YYYYYYYY",
    "O+": "YYYYYYYY",
    "A-": "..YY..YY",
    "A+": "..YY..YY",
    "B-": "....YYYY",
    "B+": "....YYYY",
    "AB-": "......YY",
    "AB+": "......YY",
}
# NBTC 2022, 8.12.3 and 11.8.1: a match is not required.
CRYO = dict.fromkeys(COLUMNS, "YYYYYYYY")
GRIDS = {
    "red_cells": RED_CELLS,
    "whole_blood": WHOLE_BLOOD,
    "plasma": PLASMA,
    "platelets": PLASMA,
    "cryo": CRYO,
}


def every():
    for component, grid in GRIDS.items():
        for patient, row in grid.items():
            for bag, mark in zip(COLUMNS, row, strict=True):
                yield component, patient, bag, mark == "Y"


class TableTests(SimpleTestCase):
    def test_all_320_combinations(self):
        seen = 0
        for component, patient, bag, allowed in every():
            with self.subTest(component=component, patient=patient, bag=bag):
                blocks, _ = group_findings(component, bag, patient)
                self.assertEqual(not blocks, allowed)
                seen += 1
        self.assertEqual(seen, 320)

    def test_platelets_can_be_set_to_a_warning(self):
        for patient, row in PLASMA.items():
            for bag, mark in zip(COLUMNS, row, strict=True):
                blocks, warnings = group_findings(
                    "platelets", bag, patient, strict_platelets=False
                )
                self.assertEqual(blocks, [])
                needs_warning = mark != "Y" or (patient[-1] == "-" and bag[-1] == "+")
                self.assertEqual(bool(warnings), needs_warning, (patient, bag))

    def test_platelets_with_visible_red_cells_follow_both_tables(self):
        for patient, row in RED_CELLS.items():
            for bag, red, plasma in zip(COLUMNS, row, PLASMA[patient], strict=True):
                blocks, _ = group_findings(
                    "platelets", bag, patient, red_cells_seen=True
                )
                self.assertEqual(not blocks, red == plasma == "Y", (patient, bag))
                blocks, _ = group_findings(
                    "platelets",
                    bag,
                    patient,
                    red_cells_seen=True,
                    strict_platelets=False,
                )
                self.assertEqual(not blocks, red == "Y", (patient, bag))

    def test_nobody_gets_red_cells_plasma_or_whole_blood_on_an_unknown_group(self):
        for component in ("red_cells", "whole_blood", "plasma", "platelets"):
            for bag in COLUMNS:
                blocks, _ = group_findings(component, bag, None)
                self.assertEqual([b.code for b in blocks], ["group_unknown"])

    def test_what_an_emergency_may_pass_when_the_group_is_unknown(self):
        """NBTC 8.19.8.2: O negative red cells; O positive only if a doctor agrees."""
        unknown = Finding("group_unknown", "")
        allowed = {
            ("red_cells", False): {"O-"},
            ("red_cells", True): {"O-", "O+"},
            ("whole_blood", False): set(),
            ("whole_blood", True): set(),
            ("plasma", False): {"AB-", "AB+"},
            ("plasma", True): {"AB-", "AB+"},
            ("platelets", False): set(COLUMNS),
        }
        for (component, accepted), bags in allowed.items():
            passed = {
                bag
                for bag in COLUMNS
                if emergency_may_pass(
                    unknown, component, bag, rh_positive_accepted=accepted
                )
            }
            self.assertEqual(passed, bags, (component, accepted))

    def test_no_emergency_passes_the_wrong_abo_group_or_a_bad_bag(self):
        for code in (
            "abo",
            "expired",
            "reactive",
            "not_ready",
            "reserved",
            "status",
            "component",
            "crossmatch_bad",
        ):
            for component in GRIDS:
                for bag in COLUMNS:
                    self.assertFalse(
                        emergency_may_pass(
                            Finding(code, ""), component, bag, rh_positive_accepted=True
                        )
                    )


class ServerTests(BloodFixtures, CareAPITestBase):
    """The same 320, through the step that really gives a bag out."""

    def setUp(self):
        super().setUp()
        self.build()

    def give(self, request, unit, emergency=None):
        """True if the server gave it out. Always undone."""
        data = SimpleNamespace(
            bag_number=unit.bag_number,
            taken_by="Helper",
            red_cells_seen=False,
            emergency=emergency,
        )
        undo = transaction.atomic()
        undo.__enter__()
        try:
            bank = Bank(self.facility, self.tech)
            request, unit = (
                bank.request(request.external_id),
                bank.unit(unit.external_id),
            )
            if not emergency:
                bank.reserve(request, unit)
            bank.give_out(request, unit, data)
        except Conflict:
            return False
        else:
            return True
        finally:
            transaction.set_rollback(True)
            undo.__exit__(None, None, None)

    def test_the_server_gives_out_exactly_what_the_tables_allow(self):
        patients = {}
        for group in COLUMNS:
            visit = self.new_visit(f"Patient {group}")
            patients[group] = (visit, self.know_group(group, visit))
        accept_all = SimpleNamespace(
            reason="Bleeding",
            doctor=self.doctor.external_id,
            accept_rh_positive=False,
        )
        for component, patient, bag, allowed in every():
            visit, sample = patients[patient]
            unit = self.new_unit(bag, component)
            request = BloodRequest.objects.create(
                facility=self.facility,
                encounter=visit,
                patient=visit.patient,
                component=component,
                units=1,
                urgency="routine",
                needed_by=self.now,
                reason="Test",
                consent=True,
                doctor=self.doctor,
                requested_by=self.doctor,
            )
            with self.subTest(component=component, patient=patient, bag=bag):
                if component in ("red_cells", "whole_blood"):
                    # Without a cross-match nothing leaves, even a perfect group.
                    self.assertFalse(self.give(request, unit))
                    # A doctor may skip the cross-match, but never the group.
                    self.assertEqual(self.give(request, unit, accept_all), allowed)
                    self.new_match(unit, sample)
                self.assertEqual(self.give(request, unit), allowed)
