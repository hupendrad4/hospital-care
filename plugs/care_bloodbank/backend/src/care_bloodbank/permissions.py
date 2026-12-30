import enum

from care.security.permissions.constants import Permission, PermissionContext
from care.security.roles.role import (
    ADMIN_ROLE,
    ADMINISTRATOR,
    DOCTOR_ROLE,
    FACILITY_ADMIN_ROLE,
    NURSE_ROLE,
)

ADMINS = [ADMIN_ROLE, FACILITY_ADMIN_ROLE, ADMINISTRATOR]


class BloodbankPermissions(enum.Enum):
    can_view_bloodbank = Permission(
        "Can see the blood stock",
        "How many bags there are. No patient or donor names, and no test results",
        PermissionContext.FACILITY,
        [*ADMINS, DOCTOR_ROLE, NURSE_ROLE],
    )
    can_manage_bloodbank_units = Permission(
        "Can receive, test, reserve and give out blood",
        "Sees donors, test results and the patients who need blood",
        PermissionContext.FACILITY,
        [ADMIN_ROLE, FACILITY_ADMIN_ROLE],
    )
    can_confirm_bloodbank_checks = Permission(
        "Can confirm blood tests as the second person",
        "Nobody can confirm their own work",
        PermissionContext.FACILITY,
        [ADMIN_ROLE, FACILITY_ADMIN_ROLE],
    )
    can_request_bloodbank_blood = Permission(
        "Can ask for blood for a patient",
        "Also needs access to the patient's visit. A doctor is always named",
        PermissionContext.FACILITY,
        [DOCTOR_ROLE, NURSE_ROLE],
    )
    can_authorise_bloodbank_blood = Permission(
        "Can be named as the doctor who orders blood",
        "Also as the doctor who accepts blood without a cross-match in an emergency",
        PermissionContext.FACILITY,
        [DOCTOR_ROLE],
    )
    can_give_bloodbank_blood = Permission(
        "Can check and give blood at the bedside",
        "Two people must check. Also needs access to the patient's visit",
        PermissionContext.FACILITY,
        [DOCTOR_ROLE, NURSE_ROLE],
    )
    can_setup_bloodbank = Permission(
        "Can change blood bank settings and prices",
        "",
        PermissionContext.FACILITY,
        ADMINS,
    )
