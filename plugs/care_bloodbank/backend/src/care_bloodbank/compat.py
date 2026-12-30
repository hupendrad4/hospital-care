"""Which blood group may be given to which patient. Pure rules, no database.

RED CELLS: NIB 2022, table "Compatible blood groups for PRBC transfusion"; the same
    rule in words is NBTC 2022, 8.12.1.
WHOLE BLOOD: only the patient's own ABO group. NIB 2022, whole blood: "Only patient's
    blood group can be used", O negative included. NBTC 8.12.1: an Rh positive patient
    may have Rh positive or negative; an Rh negative patient only negative.
PLASMA: DGHS 2025, "ABO Matching Table"; NBTC 8.12.3 and 11.7.1. These sources give no
    Rh rule for plasma, so there is none here.
PLATELETS: the same DGHS table. NBTC 8.12.4 and 11.10.1 allow another group in a
    shortage, so a hospital can choose a warning. With visible red cells the red cell
    rule applies (11.10.1). 11.10.3 is the warning about Rh.
CRYOPRECIPITATE: a match is preferred but not needed: NBTC 8.12.3 and 11.8.1.
The addresses of the sources are in constants.py.
"""

from dataclasses import dataclass

from care_bloodbank.constants import CRYO, PLASMA, PLATELETS, RED, WHOLE

RED_CELLS_FOR = {
    "O-": ("O-",),
    "O+": ("O-", "O+"),
    "A-": ("A-", "O-"),
    "A+": ("A-", "A+", "O-", "O+"),
    "B-": ("B-", "O-"),
    "B+": ("B-", "B+", "O-", "O+"),
    "AB-": ("AB-", "A-", "B-", "O-"),
    "AB+": ("AB-", "AB+", "A-", "A+", "B-", "B+", "O-", "O+"),
}
PLASMA_FOR = {
    "O": ("O", "A", "B", "AB"),
    "A": ("A", "AB"),
    "B": ("B", "AB"),
    "AB": ("AB",),
}


@dataclass(frozen=True)
class Finding:
    """A reason not to use a unit. `code` decides what an emergency may pass."""

    code: str
    text: str


def abo(group):
    return group[:-1]


def rh(group):
    return group[-1]


def red_cell_findings(unit_group, patient_group):
    if unit_group in RED_CELLS_FOR[patient_group]:
        return []
    # Would it fit if only the Rh sign were different?
    if f"{abo(unit_group)}-" in RED_CELLS_FOR[patient_group]:
        return [
            Finding("rh", f"The patient is {patient_group}: give Rh negative blood")
        ]
    return [Finding("abo", f"{unit_group} red cells are dangerous for {patient_group}")]


def whole_blood_findings(unit_group, patient_group):
    if abo(unit_group) != abo(patient_group):
        return [
            Finding(
                "abo",
                f"Whole blood must be group {abo(patient_group)}, like the patient",
            )
        ]
    return red_cell_findings(unit_group, patient_group)


def group_findings(
    component, unit_group, patient_group, *, strict_platelets=True, red_cells_seen=False
):
    """(blocks, warnings) for a patient whose group is confirmed, or None if not."""
    if patient_group is None:
        unknown = Finding("group_unknown", "The patient's blood group is not confirmed")
        soft = component == CRYO or (
            component == PLATELETS and not strict_platelets and not red_cells_seen
        )
        return ([], [unknown.text]) if soft else ([unknown], [])
    if component == RED:
        return red_cell_findings(unit_group, patient_group), []
    if component == WHOLE:
        return whole_blood_findings(unit_group, patient_group), []
    fits = abo(unit_group) in PLASMA_FOR[abo(patient_group)]
    if component == PLASMA:
        text = f"{unit_group} plasma is dangerous for {patient_group}"
        return ([] if fits else [Finding("abo", text)]), []
    if component == CRYO:
        return [], [] if fits else [f"{unit_group} is not the best match"]
    blocks, warnings = [], []
    if red_cells_seen:
        blocks += red_cell_findings(unit_group, patient_group)
    if not fits:
        text = f"{unit_group} platelets do not match {patient_group}"
        if strict_platelets:
            blocks.append(Finding("platelet_group", text))
        else:
            warnings.append(text)
    if rh(patient_group) == "-" and rh(unit_group) == "+":
        warnings.append(
            "Rh positive platelets for an Rh negative patient. "
            "For a girl or woman who may have children, ask the doctor first"
        )
    return blocks, warnings


def emergency_may_pass(  # noqa: PLR0911
    finding, component, unit_group, *, rh_positive_accepted, red_cells_seen=False
):
    """What a doctor may accept to save a life (NBTC 8.19.8). Everything else stands.

    Group not known: O negative red cells, or O positive when there is no O negative
    (8.19.8.2). For plasma the DGHS table leaves AB as the one group for everyone.
    """
    if finding.code == "crossmatch_missing":
        return True
    if finding.code == "rh":
        return rh_positive_accepted
    if finding.code == "platelet_group":
        return True
    if finding.code != "group_unknown":
        return False
    if component == RED or (component == PLATELETS and red_cells_seen):
        return unit_group == "O-" or (unit_group == "O+" and rh_positive_accepted)
    if component == PLASMA:
        return abo(unit_group) == "AB"
    return component == PLATELETS
