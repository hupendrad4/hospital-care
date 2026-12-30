from care.security.authorization.base import AuthorizationHandler

from care_kitchen.permissions import KitchenPermissions


class KitchenAccess(AuthorizationHandler):
    """CARE dispatches handlers by method name, so these names must stay unique."""

    def check_kitchen(self, user, facility, permission):
        return self.check_permission_in_facility_organization(
            [permission.name], user, facility=facility
        )

    def can_view_kitchen_in_facility(self, user, facility):
        return self.check_kitchen(user, facility, KitchenPermissions.can_view_kitchen)

    def can_update_kitchen_meal_in_facility(self, user, facility):
        return self.check_kitchen(
            user, facility, KitchenPermissions.can_update_kitchen_meal
        )

    def can_order_kitchen_diet_in_facility(self, user, facility):
        return self.check_kitchen(
            user, facility, KitchenPermissions.can_order_kitchen_diet
        )

    def can_manage_kitchen_in_facility(self, user, facility):
        return self.check_kitchen(user, facility, KitchenPermissions.can_manage_kitchen)
