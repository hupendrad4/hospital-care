"""One role per hospital job, each with only the permissions that job needs.

These stay ordinary CARE roles (is_system=False), so an administrator can still edit them in the
app. Do not register them with RoleController: CARE's sync_permissions_roles removes every
permission of a system role that the permission itself does not list.
"""

from dataclasses import dataclass

# Needed to open a facility in the app. Nothing here is about a patient or money.
BASE = (
    "can_list_facility_locations",
    "can_read_facility",
    "can_read_healthcare_service",
    "can_read_patient_identifier_config",
    "can_read_resource_category",
    "can_read_tag_config",
    "can_read_valueset",
    "can_read_workspace",
    "can_view_facility_organization",
    "can_view_organization",
    # The board without names; crew also need it to see the menu item.
    "can_view_ambulance",
    # Names and shifts only. Reasons for leave are not included.
    "can_view_roster",
)


@dataclass(frozen=True)
class HospitalRole:
    name: str
    description: str
    extra: tuple[str, ...]

    @property
    def permissions(self):
        return frozenset(BASE + self.extra)


RECEPTIONIST = HospitalRole(
    "Receptionist",
    "Registers and admits patients, books appointments and beds, and runs queues. Sees what a "
    "patient owes and takes the doctor's fee. No clinical data, other payments or discharges. "
    "Give at the top level, or in the departments of the doctors they book for.",
    (
        "can_book_bed",
        # Not can_write_encounter: it would also let them discharge patients.
        "can_create_encounter",
        "can_create_patient",
        "can_give_bed",
        "can_list_encounter",
        "can_list_booking",
        "can_list_facility_organization_users",
        "can_list_patients",
        "can_list_schedule",
        "can_list_token",
        "can_list_token_category",
        "can_list_user",
        # CARE's admission screen needs both, to show the visit and any unpaid bill.
        "can_read_account",
        "can_read_encounter",
        "can_reschedule_booking",
        "can_run_ambulance_desk",
        "can_take_opd_fee",
        "can_view_bed_board",
        "can_write_booking",
        "can_write_patient",
        "can_write_token",
    ),
)
BILLING = HospitalRole(
    "Billing",
    "Prepares bills and takes patient payments. No clinical data or insurance work. "
    "Give at the top level, or the payment screen has no locations to choose from.",
    (
        "can_create_account",
        "can_create_charge_item",
        "can_list_patients",
        "can_read_account",
        "can_read_charge_item",
        "can_read_charge_item_definition",
        "can_read_invoice",
        "can_read_payment_reconciliation",
        "can_view_bed_board",
        "can_write_invoice",
        "can_write_payment_reconciliation",
    ),
)
INSURANCE_DESK = HospitalRole(
    "Insurance Desk",
    "Prepares and submits claims and records the insurer's decision. Cannot record money received.",
    (
        "can_decide_insurance",
        "can_list_encounter",
        "can_list_patients",
        "can_read_account",
        "can_read_charge_item",
        "can_read_encounter",
        "can_read_insurance",
        "can_read_invoice",
        "can_write_insurance",
    ),
)
ACCOUNTS = HospitalRole(
    "Accounts",
    "Records money received from insurers, enters expenses and counts the cash. Cannot prepare "
    "claims, record the insurer's decision or approve large expenses. Give at the top level.",
    (
        "can_close_books_cash_day",
        "can_enter_books_expense",
        "can_list_patients",
        "can_read_account",
        "can_read_charge_item",
        "can_read_insurance",
        "can_read_invoice",
        "can_read_payment_reconciliation",
        "can_settle_insurance",
        # CARE refuses a settlement without this, even one not posted to the patient's account.
        "can_write_payment_reconciliation",
        "can_view_books",
        "can_view_hospital_report",
        "can_view_money_report",
    ),
)
LAB_TECHNICIAN = HospitalRole(
    "Lab Technician",
    "Collects samples and enters lab reports for tests a doctor ordered. No billing. "
    "A doctor or nurse closes the order.",
    (
        "can_list_patients",
        "can_read_activity_definition",
        "can_read_diagnostic_report",
        "can_read_observation_definition",
        "can_read_service_request",
        "can_read_specimen",
        "can_read_specimen_definition",
        "can_write_diagnostic_report",
        # Not can_write_service_request: it would let them close orders, but also place them
        # from the test menu, which adds charges.
        "can_write_specimen",
    ),
)
STORE_MANAGER = HospitalRole(
    "Store Manager",
    "Requests, receives and moves stock. No clinical data or billing. "
    "Give at the top level to allow adding new batches.",
    (
        "can_read_charge_item_definition",
        "can_read_inventory_item",
        "can_read_product",
        "can_read_product_knowledge",
        "can_read_supply_delivery",
        "can_read_supply_request",
        "can_set_stock_level",
        "can_view_stock_report",
        "can_write_external_supply_delivery",
        # CARE honours this one only for people added to the facility's top-level department.
        "can_write_product",
        "can_write_supply_delivery",
        "can_write_supply_request",
    ),
)
DUTY_MANAGER = HospitalRole(
    "Duty Manager",
    "Plans the duty roster and decides leave. No clinical data or billing. "
    "For a head nurse, add it in a second department next to the Nurse role.",
    (
        "can_decide_leave",
        "can_manage_roster",
        "can_mark_attendance",
    ),
)
PAYROLL_OFFICER = HospitalRole(
    "Payroll Officer",
    "Sets salaries, makes the monthly pay final and records payments. No clinical data or "
    "patient bills, and cannot see why someone was on leave. Give at the top level.",
    (
        "can_manage_payroll",
        "can_view_payroll",
    ),
)
KITCHEN_STAFF = HospitalRole(
    "Kitchen Staff",
    "Sees the meal list and marks meals as prepared, delivered or not eaten. Cannot change a "
    "diet. No diagnosis or other clinical data.",
    (
        "can_update_kitchen_meal",
        "can_view_kitchen",
    ),
)
AMBULANCE_DESK = HospitalRole(
    "Ambulance Desk",
    "Takes ambulance calls, sends vehicles and follows trips. Sees callers and patients of "
    "trips. No clinical data or payments. Give at the top level.",
    (
        # Covers every kind of charge: CARE has no narrower one for a trip's price.
        "can_create_charge_item",
        "can_list_encounter",
        "can_run_ambulance_desk",
    ),
)
ACCOUNTS_APPROVER = HospitalRole(
    "Accounts Approver",
    "Approves large expenses and confirms the cash count. Cannot enter expenses. "
    "Give at the top level.",
    (
        "can_approve_books_expense",
        "can_close_books_cash_day",
        "can_view_books",
    ),
)
BLOOD_BANK_TECHNICIAN = HospitalRole(
    "Blood Bank Technician",
    "Receives, tests, matches and gives out blood. Another person must confirm their work.",
    (
        "can_confirm_bloodbank_checks",
        "can_manage_bloodbank_units",
        "can_view_bloodbank",
    ),
)

ROLES = (
    RECEPTIONIST,
    BILLING,
    INSURANCE_DESK,
    ACCOUNTS,
    LAB_TECHNICIAN,
    STORE_MANAGER,
    DUTY_MANAGER,
    PAYROLL_OFFICER,
    KITCHEN_STAFF,
    AMBULANCE_DESK,
    ACCOUNTS_APPROVER,
    BLOOD_BANK_TECHNICIAN,
)
