import enum

from care.security.permissions.constants import Permission, PermissionContext
from care.security.roles.role import (
    ADMIN_ROLE,
    ADMINISTRATOR,
    DOCTOR_ROLE,
    FACILITY_ADMIN_ROLE,
    NURSE_ROLE,
    STAFF_ROLE,
)

ADMINS = [ADMIN_ROLE, FACILITY_ADMIN_ROLE, ADMINISTRATOR]


class BedPermissions(enum.Enum):
    can_view_bed_board = Permission(
        "Can see the bed board",
        "Patient names also need access to the patient's encounter",
        PermissionContext.FACILITY,
        [*ADMINS, DOCTOR_ROLE, NURSE_ROLE, STAFF_ROLE],
    )
    can_book_bed = Permission(
        "Can book a bed ahead and cancel bookings",
        "",
        PermissionContext.FACILITY,
        [*ADMINS, DOCTOR_ROLE, NURSE_ROLE],
    )
    can_give_bed = Permission(
        "Can give a newly admitted patient their first bed",
        "Moving a patient or ending a stay needs access to update the visit",
        PermissionContext.FACILITY,
        [*ADMINS, DOCTOR_ROLE, NURSE_ROLE],
    )
    can_set_bed_status = Permission(
        "Can mark a bed as ready, being cleaned or out of use",
        "",
        PermissionContext.FACILITY,
        [*ADMINS, NURSE_ROLE],
    )
    can_manage_bed_category = Permission(
        "Can set up bed categories and their prices",
        "",
        PermissionContext.FACILITY,
        ADMINS,
    )
