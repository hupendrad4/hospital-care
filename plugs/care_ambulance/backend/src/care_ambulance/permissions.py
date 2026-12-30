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


class AmbulancePermissions(enum.Enum):
    can_view_ambulance = Permission(
        "Can see the ambulance board",
        "Without names, phone numbers or addresses. Crew always see their own trips",
        PermissionContext.FACILITY,
        [*ADMINS, DOCTOR_ROLE, NURSE_ROLE, STAFF_ROLE],
    )
    can_run_ambulance_desk = Permission(
        "Can take ambulance calls and run trips",
        "Sees callers and patients, and the history of trips. Adding a trip to a bill "
        "also needs the permission to create charges",
        PermissionContext.FACILITY,
        ADMINS,
    )
    can_manage_ambulance = Permission(
        "Can manage ambulances, their crew and prices",
        "",
        PermissionContext.FACILITY,
        ADMINS,
    )
