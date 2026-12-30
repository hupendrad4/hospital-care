from care.emr.models import FacilityLocationEncounter
from care.emr.resources.encounter.constants import COMPLETED_CHOICES
from care.security.authorization.base import (
    AuthorizationController,
    AuthorizationHandler,
)
from care.security.permissions.encounter import EncounterPermissions

from care_beds.permissions import BedPermissions


class BedAccess(AuthorizationHandler):
    """CARE dispatches handlers by method name, so these names must stay unique."""

    def check_beds(self, user, facility, permission):
        return self.check_permission_in_facility_organization(
            [permission.name], user, facility=facility
        )

    def can_assign_location_to_encounter_obj(self, user, encounter):
        """Widens CARE's rule so the front desk can place someone they admit."""
        if AuthorizationController.call("can_update_encounter_obj", user, encounter):
            return True
        if encounter.status in COMPLETED_CHOICES:
            return False
        has_bed = FacilityLocationEncounter.objects.filter(
            encounter=encounter, status="active"
        ).exists()
        return not has_bed and self.check_permission_in_facility_organization(
            [BedPermissions.can_give_bed.name],
            user,
            orgs=encounter.facility_organization_cache,
        )

    def can_move_between_beds_in_facility(self, user, facility):
        return self.check_beds(user, facility, EncounterPermissions.can_write_encounter)

    def can_view_bed_board_in_facility(self, user, facility):
        return self.check_beds(user, facility, BedPermissions.can_view_bed_board)

    def can_book_bed_in_facility(self, user, facility):
        return self.check_beds(user, facility, BedPermissions.can_book_bed)

    def can_set_bed_status_in_facility(self, user, facility):
        return self.check_beds(user, facility, BedPermissions.can_set_bed_status)

    def can_manage_bed_category_in_facility(self, user, facility):
        return self.check_beds(user, facility, BedPermissions.can_manage_bed_category)
