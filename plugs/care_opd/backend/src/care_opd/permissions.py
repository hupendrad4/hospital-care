import enum

from care.security.permissions.constants import Permission, PermissionContext
from care.security.roles.role import (
    ADMIN_ROLE,
    ADMINISTRATOR,
    FACILITY_ADMIN_ROLE,
    STAFF_ROLE,
)


class OpdPermissions(enum.Enum):
    """Who may see and move patients follows CARE's own token and booking rights."""

    can_manage_opd_screen = Permission(
        "Can set up waiting-room screens and room names",
        "A screen's link shows today's token numbers without signing in",
        PermissionContext.FACILITY,
        [ADMIN_ROLE, FACILITY_ADMIN_ROLE, ADMINISTRATOR],
    )
    # Narrower than CARE's own payment right: only the fee of a visit to a doctor today.
    can_take_opd_fee = Permission(
        "Can take the doctor's fee at the reception",
        "Bills and records the fee of today's visit. No other bills or payments",
        PermissionContext.FACILITY,
        [ADMIN_ROLE, FACILITY_ADMIN_ROLE, ADMINISTRATOR, STAFF_ROLE],
    )
