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


class KitchenPermissions(enum.Enum):
    can_view_kitchen = Permission(
        "Can see the kitchen's meal list",
        "Shows the name, bed, diet and food allergies of every admitted patient",
        PermissionContext.FACILITY,
        [*ADMINS, NURSE_ROLE],
    )
    can_update_kitchen_meal = Permission(
        "Can mark meals as prepared, delivered or not eaten",
        "",
        PermissionContext.FACILITY,
        [*ADMINS, NURSE_ROLE],
    )
    can_order_kitchen_diet = Permission(
        "Can set a patient's diet, nothing by mouth and visitor meals",
        "Also needs access to the patient's visit",
        PermissionContext.FACILITY,
        [DOCTOR_ROLE, NURSE_ROLE],
    )
    can_manage_kitchen = Permission(
        "Can set up diets, meal times and visitor meal prices",
        "",
        PermissionContext.FACILITY,
        ADMINS,
    )
