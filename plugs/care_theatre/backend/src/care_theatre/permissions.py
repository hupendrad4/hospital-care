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

ADMINS = [ADMIN_ROLE, FACILITY_ADMIN_ROLE]


class TheatrePermissions(enum.Enum):
    can_read_theatre_schedule = Permission(
        "Can read the operating theatre schedule",
        "Opening a case also needs access to the encounter's clinical data, or a named role on the case",
        PermissionContext.FACILITY,
        [*ADMINS, ADMINISTRATOR, DOCTOR_ROLE, NURSE_ROLE, STAFF_ROLE],
    )
    can_manage_theatre_room = Permission(
        "Can set up operating theatre rooms",
        "",
        PermissionContext.FACILITY,
        ADMINS,
    )
    can_write_theatre_case = Permission(
        "Can request, edit and schedule surgery",
        "",
        PermissionContext.FACILITY,
        [*ADMINS, DOCTOR_ROLE, NURSE_ROLE],
    )
    can_progress_theatre_case = Permission(
        "Can move a surgery through its stages and record items used",
        "",
        PermissionContext.FACILITY,
        [*ADMINS, DOCTOR_ROLE, NURSE_ROLE],
    )
    can_sign_theatre_checklist = Permission(
        "Can sign theatre checklists",
        "",
        PermissionContext.FACILITY,
        [DOCTOR_ROLE, NURSE_ROLE],
    )
    can_write_theatre_note = Permission(
        "Can write and sign operation and anaesthesia notes",
        "Also required to be named as surgeon or anaesthetist",
        PermissionContext.FACILITY,
        [DOCTOR_ROLE],
    )
