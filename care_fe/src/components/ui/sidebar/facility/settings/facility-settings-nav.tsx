import { TFunction } from "i18next";
import {
  Activity,
  ArrowUpRight,
  Blocks,
  BookOpen,
  Building2,
  ClipboardList,
  FileText,
  HeartPulse,
  IdCard,
  IndianRupee,
  LayoutDashboard,
  ListChecks,
  LucideIcon,
  MapPin,
  Monitor,
  Network,
  Package,
  Printer,
  Receipt,
  SlidersHorizontal,
  Stethoscope,
  Syringe,
  Tags,
  TestTubeDiagonal,
  Ticket,
  Wallet,
} from "lucide-react";
import { Fragment } from "react";
import { useTranslation } from "react-i18next";

import { Separator } from "@/components/ui/separator";
import { NavigationLink, NavMain } from "@/components/ui/sidebar/nav-main";

import { getPermissions } from "@/common/Permissions";

import { usePermissions } from "@/context/PermissionContext";
import { useIsOff } from "@/features";
import useCurrentFacility from "@/pages/Facility/utils/useCurrentFacility";

interface SettingsPermissions {
  canUpdateFacility: boolean;
  canReadRates: boolean;
  canListTokenCategories: boolean;
  canReadPatientIdentifierConfig: boolean;
  canListTemplate: boolean;
  canReadImmunizationPolicy: boolean;
  canManageReferralAvailability: boolean;
}

interface SettingsPage {
  path: string;
  title: string;
  icon: LucideIcon;
  permission?: keyof SettingsPermissions;
  /** Left out when this part of the app is switched off. */
  part?: string;
}

interface SettingsGroup {
  label?: string;
  pages: SettingsPage[];
}

const SETTINGS_GROUPS: SettingsGroup[] = [
  {
    pages: [
      {
        path: "settings/setup",
        title: "hospital_setup",
        icon: SlidersHorizontal,
        permission: "canUpdateFacility",
      },
      {
        path: "settings/rates",
        title: "rate_list",
        icon: IndianRupee,
        permission: "canReadRates",
      },
      { path: "settings/general", title: "general", icon: Building2 },
      {
        path: "settings/plan",
        title: "plan_and_features",
        icon: Blocks,
        permission: "canUpdateFacility",
      },
    ],
  },
  {
    label: "facility",
    pages: [
      { path: "settings/departments", title: "departments", icon: Network },
      { path: "settings/locations", title: "locations", icon: MapPin },
      { path: "settings/devices", title: "devices", icon: Monitor },
      {
        path: "settings/token_category",
        title: "token_category",
        icon: Ticket,
        permission: "canListTokenCategories",
      },
      {
        path: "settings/patient_identifier_config",
        title: "patient_identifier_config",
        icon: IdCard,
        permission: "canReadPatientIdentifierConfig",
      },
      { path: "settings/tag_config", title: "tag_config", icon: Tags },
      {
        path: "settings/print-templates",
        title: "print_templates",
        icon: Printer,
        permission: "canUpdateFacility",
      },
    ],
  },
  {
    label: "clinical",
    pages: [
      {
        path: "settings/referrals",
        title: "referral_availability",
        icon: ArrowUpRight,
        permission: "canManageReferralAvailability",
      },
      {
        path: "settings/immunization-policies",
        title: "immunization_policies",
        icon: Syringe,
        permission: "canReadImmunizationPolicy",
      },
      {
        path: "settings/healthcare_services",
        title: "healthcare_services",
        icon: Stethoscope,
      },
      {
        path: "settings/specimen_definitions",
        title: "specimen_definitions",
        icon: TestTubeDiagonal,
        part: "lab",
      },
      {
        path: "settings/observation_definitions",
        title: "observation_definitions",
        icon: HeartPulse,
      },
      {
        path: "settings/activity_definitions",
        title: "activity_definitions",
        icon: Activity,
      },
    ],
  },
  {
    label: "forms",
    pages: [
      {
        path: "settings/questionnaires",
        title: "questionnaire_other",
        icon: ClipboardList,
      },
      { path: "settings/valuesets", title: "valuesets", icon: ListChecks },
      {
        path: "template",
        title: "templates",
        icon: FileText,
        permission: "canListTemplate",
      },
      {
        path: "settings/responses",
        title: "responses",
        icon: ClipboardList,
      },
    ],
  },
  {
    label: "inventory",
    pages: [
      {
        path: "settings/product_knowledge",
        title: "product_knowledge",
        icon: BookOpen,
        part: "pharmacy",
      },
      {
        path: "settings/product",
        title: "product",
        icon: Package,
        part: "pharmacy",
      },
    ],
  },
  {
    label: "billing",
    pages: [
      { path: "settings/billing", title: "billing", icon: Wallet },
      {
        path: "settings/charge_item_definitions",
        title: "charge_item_definitions",
        icon: Receipt,
      },
    ],
  },
  {
    label: "advanced",
    pages: [
      {
        path: "settings/workspaces",
        title: "workspaces",
        icon: LayoutDashboard,
      },
    ],
  },
];

const BILLING_PAGES = [
  { path: "discount_codes", title: "discount_codes", header: "discount" },
  { path: "discount_components", title: "discount_components" },
  { path: "discount_configuration", title: "discount_configuration" },
  { path: "tax_codes", title: "tax_codes", header: "tax" },
  { path: "tax_components", title: "tax_components" },
  {
    path: "informational_codes",
    title: "informational_codes",
    header: "informational",
  },
  { path: "settings", title: "settings", header: "configuration" },
];

const matchesPage = (path: string, page: string) =>
  path === page || path.startsWith(`${page}/`);

export function getFacilitySettingsPageTitle(
  pathname: string,
  t: TFunction,
): string {
  const path =
    pathname
      .split(/[?#]/)[0]
      .match(/^\/facility\/[^/]+\/(.*)/)?.[1]
      .replace(/\/+$/, "") ?? "";

  const billingPage = BILLING_PAGES.find((page) =>
    matchesPage(path, `settings/billing/${page.path}`),
  );
  if (billingPage) return t(billingPage.title);

  const page = SETTINGS_GROUPS.flatMap((group) => group.pages).find((page) =>
    matchesPage(path, page.path),
  );
  return t(page?.title ?? "settings");
}

export function FacilitySettingsNav() {
  const { t } = useTranslation();
  const { facilityId, facility } = useCurrentFacility();
  const { hasPermission } = usePermissions();
  const isOff = useIsOff();
  const permissions = {
    ...getPermissions(hasPermission, facility?.permissions ?? []),
    canUpdateFacility: getPermissions(
      hasPermission,
      facility?.root_org_permissions ?? [],
    ).canUpdateFacility,
    canReadRates: hasPermission(
      "can_read_charge_item_definition",
      facility?.permissions ?? [],
    ),
  };
  const baseUrl = `/facility/${facilityId}`;

  return (
    <>
      {SETTINGS_GROUPS.map((group, index) => {
        const links: NavigationLink[] = group.pages.map((page) => ({
          id: `facility.settings.${page.path.replace(/^settings\//, "")}`,
          name: t(page.title),
          url: `${baseUrl}/${page.path}`,
          icon: <page.icon />,
          visibility:
            !(page.part && isOff(page.part)) &&
            (page.permission ? permissions[page.permission] : true),
          children:
            page.path === "settings/billing"
              ? BILLING_PAGES.map((billingPage) => ({
                  id: `facility.settings.billing.${billingPage.path}`,
                  name: t(billingPage.title),
                  url: `${baseUrl}/settings/billing/${billingPage.path}`,
                  header: billingPage.header
                    ? t(billingPage.header)
                    : undefined,
                }))
              : undefined,
        }));

        if (links.every((link) => link.visibility === false)) return null;
        return (
          <Fragment key={group.label ?? "general"}>
            {index > 0 && (
              <Separator
                variant="inset"
                className="mx-3 data-horizontal:w-auto group-data-[collapsible=icon]:mx-2"
              />
            )}
            <NavMain
              label={group.label ? t(group.label) : undefined}
              links={links}
            />
          </Fragment>
        );
      })}
    </>
  );
}
