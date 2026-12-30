import enum

from care.security.authorization.base import AuthorizationHandler
from care.security.permissions.constants import Permission, PermissionContext
from care.security.roles.role import (
    ADMIN_ROLE,
    ADMINISTRATOR,
    DOCTOR_ROLE,
    FACILITY_ADMIN_ROLE,
    STAFF_ROLE,
)

BILLING_ROLES = [FACILITY_ADMIN_ROLE, ADMIN_ROLE, STAFF_ROLE]


class InsurancePermissions(enum.Enum):
    can_manage_insurance_payer = Permission(
        "Can Manage Insurance Payers",
        "Add and edit insurers, TPAs, schemes and corporate payers",
        PermissionContext.FACILITY,
        [FACILITY_ADMIN_ROLE, ADMIN_ROLE],
    )
    can_read_insurance = Permission(
        "Can Read Insurance Records",
        "Read payers, policies, pre-authorisations and claims",
        PermissionContext.FACILITY,
        [*BILLING_ROLES, ADMINISTRATOR, DOCTOR_ROLE],
    )
    can_write_insurance = Permission(
        "Can Write Insurance Records",
        "Prepare policies, pre-authorisations and claims, and mark them submitted",
        PermissionContext.FACILITY,
        BILLING_ROLES,
    )
    can_decide_insurance = Permission(
        "Can Record Insurance Decisions",
        "Record a payer's query, approval or rejection",
        PermissionContext.FACILITY,
        BILLING_ROLES,
    )
    can_settle_insurance = Permission(
        "Can Record Insurance Settlements",
        "Record and reverse money received from a payer",
        PermissionContext.FACILITY,
        BILLING_ROLES,
    )


class InsuranceAccess(AuthorizationHandler):
    # Method names are global in CARE, so each one names insurance.
    def check_insurance(self, permission, user, facility):
        return self.check_permission_in_facility_organization(
            [permission.name], user, facility=facility
        )

    def can_manage_insurance_payer_in_facility(self, user, facility):
        return self.check_insurance(
            InsurancePermissions.can_manage_insurance_payer, user, facility
        )

    def can_read_insurance_in_facility(self, user, facility):
        return self.check_insurance(
            InsurancePermissions.can_read_insurance, user, facility
        )

    def can_write_insurance_in_facility(self, user, facility):
        return self.check_insurance(
            InsurancePermissions.can_write_insurance, user, facility
        )

    def can_decide_insurance_in_facility(self, user, facility):
        return self.check_insurance(
            InsurancePermissions.can_decide_insurance, user, facility
        )

    def can_settle_insurance_in_facility(self, user, facility):
        return self.check_insurance(
            InsurancePermissions.can_settle_insurance, user, facility
        )
