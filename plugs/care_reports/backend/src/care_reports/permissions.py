import enum

from care.security.permissions.constants import Permission, PermissionContext
from care.security.roles.role import (
    ADMIN_ROLE,
    ADMINISTRATOR,
    FACILITY_ADMIN_ROLE,
    PHARMACIST_ROLE,
)

ADMINS = [ADMIN_ROLE, FACILITY_ADMIN_ROLE, ADMINISTRATOR]


class ReportPermissions(enum.Enum):
    can_view_hospital_report = Permission(
        "Can see how busy the hospital is",
        "Beds, admissions, discharges, visits and surgeries, as numbers only",
        PermissionContext.FACILITY,
        ADMINS,
    )
    can_view_money_report = Permission(
        "Can see the hospital's income and unpaid bills",
        "",
        PermissionContext.FACILITY,
        ADMINS,
    )
    can_view_stock_report = Permission(
        "Can see low and expiring stock",
        "",
        PermissionContext.FACILITY,
        [*ADMINS, PHARMACIST_ROLE],
    )
    can_set_stock_level = Permission(
        "Can set when an item counts as low",
        "",
        PermissionContext.FACILITY,
        [*ADMINS, PHARMACIST_ROLE],
    )
