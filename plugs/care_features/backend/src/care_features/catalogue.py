"""The parts that can be switched on and off, and the ready packages.

The provider's panel and every hospital read this same file. It must not import Django.
Patients, appointments, visits, prescriptions, billing and settings are always there.
"""

from typing import NamedTuple


class Part(NamedTuple):
    name: str
    about: str
    app: str = ""  # the add-on that is this part; none: a part of CARE itself
    needs: tuple[str, ...] = ()


PARTS = {
    "opd": Part(
        "OPD queue and TV screen",
        "Today's patients, tokens, the waiting-room screen and SMS reminders",
        "care_opd",
    ),
    "reports": Part(
        "Reports", "Daily figures for patients, money and stock", "care_reports"
    ),
    "books": Part(
        "Accounts, GST and online payment",
        "Income, expenses, GST papers and paying a bill by phone",
        "care_books",
    ),
    "lab": Part("Laboratory", "Samples and test reports"),
    "pharmacy": Part("Pharmacy", "Giving out medicines and keeping the stock"),
    "beds": Part(
        "Beds and admission", "Wards, bed booking and bed charges", "care_beds"
    ),
    "insurance": Part("Insurance", "Policies, approvals and claims", "care_insurance"),
    "theatre": Part(
        "Operation theatre",
        "Surgery list, safety checks and items used",
        "care_theatre",
        ("pharmacy",),
    ),
    "shifts": Part("Staff duty", "Duty rota and leave", "care_shifts"),
    "payroll": Part(
        "Salary", "Attendance, salary, PF, ESI and tax", "care_payroll", ("shifts",)
    ),
    "kitchen": Part(
        "Kitchen",
        "Diets and meal trays for admitted patients",
        "care_kitchen",
        ("beds",),
    ),
    "ambulance": Part("Ambulance", "Trips, vehicles and drivers", "care_ambulance"),
    "bloodbank": Part("Blood bank", "Donors, blood stock and issue", "care_bloodbank"),
}

_CLINIC = ("opd", "reports")
_SMALL = (*_CLINIC, "books", "lab", "pharmacy", "beds", "insurance")
_BIG = (*_SMALL, "theatre", "shifts", "payroll")
PACKAGES = {
    "clinic": ("Clinic", frozenset(_CLINIC)),
    "small": ("Small hospital", frozenset(_SMALL)),
    "big": ("Big hospital", frozenset(_BIG)),
}


def complete(keys):
    """The known parts among `keys`, together with every part they need."""
    result, todo = set(), [key for key in keys if key in PARTS]
    while todo:
        key = todo.pop()
        if key not in result:
            result.add(key)
            todo.extend(PARTS[key].needs)
    return frozenset(result)


def without(keys, key):
    """`keys` after switching `key` off, and with it every part that needs it."""
    left = set(complete(keys)) - {key}
    while gone := {k for k in left if not set(PARTS[k].needs) <= left}:
        left -= gone
    return frozenset(left)


def package_of(keys):
    return next((k for k, (_, parts) in PACKAGES.items() if parts == set(keys)), "")
