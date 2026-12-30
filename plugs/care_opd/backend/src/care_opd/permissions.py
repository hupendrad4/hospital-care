import enum

from care.security.permissions.constants import Permission, PermissionContext
from care.security.roles.role import (
    ADMIN_ROLE,
    ADMINISTRATOR,
    FACILITY_ADMIN_ROLE,
)


class OpdPermissions(enum.Enum):
    """Who may see and move patients follows CARE's own token and booking rights."""

    can_manage_opd_screen = Permission(
        "Can set up waiting-room screens and room names",
        "A screen's link shows today's token numbers without signing in",
        PermissionContext.FACILITY,
        [ADMIN_ROLE, FACILITY_ADMIN_ROLE, ADMINISTRATOR],
    )
