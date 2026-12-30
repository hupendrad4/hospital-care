"""Checklist wording.

Written for this plugin. It is not a copy or translation of any published
checklist and has not been clinically validated: each hospital must review it.
Sign-offs store a copy of the wording, so edits here never alter past records.
Raise VERSION whenever an item changes.

A critical item can only be confirmed. Any other item may be marked not done,
with an explanation, or not applicable.
"""

VERSION = "2026.1"


def _item(key, text, *, critical=False):
    return {"key": key, "text": text, "critical": critical}


STAGES = {
    "preoperative": {
        "title": "Preparation for theatre",
        "items": [
            _item(
                "identity",
                "Name, date of birth and hospital number on the wristband agree with the chart",
                critical=True,
            ),
            _item(
                "operation",
                "The patient, or the person speaking for them, describes the same operation and side as the booking",
                critical=True,
            ),
            _item(
                "allergies",
                "Allergies and past drug reactions are written on the chart",
                critical=True,
            ),
            _item(
                "consent", "A signed consent form for this operation is in the chart"
            ),
            _item("site", "The operation site is marked on the skin"),
            _item(
                "fasting",
                "Time of last food and drink is recorded and accepted by the anaesthetist",
            ),
            _item("assessment", "The anaesthetic assessment is finished"),
            _item(
                "results",
                "Blood results and scans needed for this operation are available",
            ),
            _item("blood", "Blood grouping and any blood order are arranged"),
            _item(
                "medicines",
                "Regular medicines are reviewed, including blood thinners and diabetes treatment",
            ),
            _item(
                "belongings",
                "Jewellery, dentures, lenses and other loose items are removed or secured",
            ),
        ],
    },
    "before_anaesthesia": {
        "title": "Before anaesthesia",
        "items": [
            _item(
                "identity",
                "A theatre team member has matched the wristband to the chart and booking",
                critical=True,
            ),
            _item(
                "operation",
                "Operation and side on the booking agree with the chart and any consent form",
                critical=True,
            ),
            _item(
                "allergies",
                "Allergies have been said aloud to the anaesthesia team",
                critical=True,
            ),
            _item(
                "equipment",
                "Anaesthesia machine, suction and patient monitors are tested and working",
                critical=True,
            ),
            _item("site", "The skin mark is visible and on the planned side"),
            _item(
                "airway",
                "An airway plan is agreed and backup airway equipment is in the room",
            ),
            _item(
                "blood_loss",
                "Likely blood loss is discussed; drips and blood products match the plan",
            ),
        ],
    },
    "before_incision": {
        "title": "Before incision",
        "items": [
            _item(
                "pause",
                "The room has stopped to read aloud and agree the patient, operation, side and position",
                critical=True,
            ),
            _item(
                "sterility",
                "Sterile indicators are checked and the instruments and implants needed are in the room",
                critical=True,
            ),
            _item("team", "Everyone present has said their name and job"),
            _item("antibiotic", "Antibiotic given and its timing checked"),
            _item(
                "surgeon_plan",
                "The surgeon has described the hard steps, expected length and plan for heavy bleeding",
            ),
            _item(
                "anaesthesia_plan",
                "The anaesthetist has shared concerns specific to this patient",
            ),
            _item("images", "The right scans are on display, the correct way round"),
            _item("skin", "Skin preparation is dry before diathermy is used"),
        ],
    },
    "before_leaving": {
        "title": "Before leaving theatre",
        "items": [
            _item(
                "operation",
                "The operation actually performed is agreed by the team",
                critical=True,
            ),
            _item(
                "counts",
                "Final swab, needle and instrument counts match the opening counts",
            ),
            _item(
                "specimens",
                "Specimen pots carry the right patient details, read back aloud",
            ),
            _item("items", "Implants and lot numbers are recorded on this case"),
            _item("faults", "Equipment faults have been reported"),
            _item(
                "recovery",
                "Pain relief, fluids, monitoring and warning signs are handed to recovery staff",
            ),
        ],
    },
}
