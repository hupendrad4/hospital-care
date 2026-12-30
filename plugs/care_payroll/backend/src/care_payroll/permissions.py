import enum

from care.security.permissions.constants import Permission, PermissionContext
from care.security.roles.role import (
    ADMIN_ROLE,
    ADMINISTRATOR,
    FACILITY_ADMIN_ROLE,
)

ADMINS = [ADMIN_ROLE, FACILITY_ADMIN_ROLE, ADMINISTRATOR]


class PayrollPermissions(enum.Enum):
    can_mark_attendance = Permission(
        "Can see who has arrived and mark attendance",
        "Nobody can mark their own. Does not show pay",
        PermissionContext.FACILITY,
        ADMINS,
    )
    can_view_payroll = Permission(
        "Can see everyone's pay",
        "Everyone can always see their own final payslips",
        PermissionContext.FACILITY,
        ADMINS,
    )
    can_manage_payroll = Permission(
        "Can set salaries and make the monthly pay final",
        "Nobody can change their own pay",
        PermissionContext.FACILITY,
        ADMINS,
    )
