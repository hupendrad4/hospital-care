import { useTranslation } from "react-i18next";

import type { NavigationLink } from "@/components/ui/sidebar/nav-main";

import { useCareApps } from "@/hooks/useCareApps";

import { usePermissions } from "@/context/PermissionContext";
import useCurrentFacility from "@/pages/Facility/utils/useCurrentFacility";

/** Links of the add-ons. One that names permissions shows to people with any of them. */
export function usePluginLinks() {
  const { t } = useTranslation();
  const careApps = useCareApps();
  const { hasPermission } = usePermissions();
  const { facility } = useCurrentFacility();
  return (
    careApps.flatMap((c) =>
      !c.isLoading && c.navItems ? c.navItems : [],
    ) as NavigationLink[]
  )
    .filter(
      ({ anyPermission }) =>
        !anyPermission ||
        anyPermission.some((permission) =>
          hasPermission(permission, facility?.permissions ?? []),
        ),
    )
    .map((link) => ({
      ...link,
      // The app's own language file holds the menu names, since an add-on's file loads later.
      name: t(`menu__${link.name.toLowerCase().replace(/\W+/g, "_")}`, {
        defaultValue: link.name,
      }),
    }));
}
