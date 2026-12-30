import enum

from care.security.permissions.constants import Permission, PermissionContext
from care.security.roles.role import (
    ADMIN_ROLE,
    ADMINISTRATOR,
    DOCTOR_ROLE,
    FACILITY_ADMIN_ROLE,
    NURSE_ROLE,
    PHARMACIST_ROLE,
    STAFF_ROLE,
    VOLUNTEER_ROLE,
)

ADMINS = [ADMIN_ROLE, FACILITY_ADMIN_ROLE, ADMINISTRATOR]


class RosterPermissions(enum.Enum):
    can_view_roster = Permission(
        "Can see who works when",
        "Everyone can always see their own shifts and ask for leave",
        PermissionContext.FACILITY,
        [
            *ADMINS,
            DOCTOR_ROLE,
            NURSE_ROLE,
            PHARMACIST_ROLE,
            STAFF_ROLE,
            VOLUNTEER_ROLE,
        ],
    )
    can_manage_roster = Permission(
        "Can plan and publish the duty roster",
        "Also shift times and how many people each ward needs",
        PermissionContext.FACILITY,
        ADMINS,
    )
    can_decide_leave = Permission(
        "Can approve or refuse leave",
        "Sees the reason for leave. Nobody can decide their own",
        PermissionContext.FACILITY,
        ADMINS,
    )
