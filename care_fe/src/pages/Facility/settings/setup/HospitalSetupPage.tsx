import { Link, Navigate } from "@tanstack/react-router";
import {
  Ambulance,
  BadgePercent,
  BedDouble,
  Building2,
  CalendarClock,
  ChevronRight,
  ConciergeBell,
  Droplet,
  IndianRupee,
  Landmark,
  LucideIcon,
  Network,
  Package,
  Printer,
  QrCode,
  Scissors,
  ShieldCheck,
  TestTubeDiagonal,
  Tv,
  Users,
  Utensils,
  Wallet,
} from "lucide-react";
import { useTranslation } from "react-i18next";

import PageHeadTitle from "@/components/Common/PageHeadTitle";

import { usePermissions } from "@/context/PermissionContext";
import { useIsOff } from "@/features";
import useCurrentFacility from "@/pages/Facility/utils/useCurrentFacility";

interface Step {
  /** Text: setup__<key> and setup_about__<key>. */
  key: string;
  path: string;
  hash?: string;
  icon: LucideIcon;
  permission: string;
  /** Left out when this part of the app is switched off. */
  part?: string;
}

const STEPS: { title: string; steps: Step[] }[] = [
  {
    title: "setup_group_hospital",
    steps: [
      {
        key: "details",
        path: "settings/general",
        icon: Building2,
        permission: "can_update_facility",
      },
      {
        key: "departments",
        path: "settings/departments",
        icon: Network,
        permission: "can_create_facility_organization",
      },
      {
        key: "staff",
        path: "users",
        icon: Users,
        permission: "can_manage_facility_organization_users",
      },
      {
        key: "counters",
        path: "settings/healthcare_services",
        icon: ConciergeBell,
        permission: "can_write_healthcare_service",
      },
      {
        key: "print",
        path: "settings/print-templates",
        icon: Printer,
        permission: "can_update_facility",
      },
    ],
  },
  {
    title: "setup_group_rates",
    steps: [
      {
        key: "rates",
        path: "settings/rates",
        icon: IndianRupee,
        permission: "can_write_charge_item_definition",
      },
      {
        key: "beds",
        path: "beds/setup",
        icon: BedDouble,
        permission: "can_manage_bed_category",
        part: "beds",
      },
      {
        key: "discounts",
        path: "settings/billing/discount_components",
        icon: BadgePercent,
        permission: "can_update_facility",
      },
      {
        key: "gst",
        path: "books",
        hash: "gst",
        icon: Landmark,
        permission: "can_manage_books",
        part: "books",
      },
      {
        key: "payments",
        path: "books",
        hash: "settings",
        icon: QrCode,
        permission: "can_manage_books",
        part: "books",
      },
      {
        key: "payers",
        path: "insurance/payers",
        icon: ShieldCheck,
        permission: "can_manage_insurance_payer",
        part: "insurance",
      },
    ],
  },
  {
    title: "setup_group_work",
    steps: [
      {
        key: "lab",
        path: "settings/activity_definitions",
        icon: TestTubeDiagonal,
        permission: "can_write_activity_definition",
        part: "lab",
      },
      {
        key: "medicines",
        path: "settings/product",
        icon: Package,
        permission: "can_write_product",
        part: "pharmacy",
      },
      {
        key: "theatre",
        path: "theatre",
        icon: Scissors,
        permission: "can_manage_theatre_room",
        part: "theatre",
      },
      {
        key: "opd",
        path: "opd",
        icon: Tv,
        permission: "can_manage_opd_screen",
        part: "opd",
      },
      {
        key: "ambulance",
        path: "ambulance",
        icon: Ambulance,
        permission: "can_manage_ambulance",
        part: "ambulance",
      },
      {
        key: "kitchen",
        path: "kitchen",
        icon: Utensils,
        permission: "can_manage_kitchen",
        part: "kitchen",
      },
      {
        key: "bloodbank",
        path: "blood-bank",
        icon: Droplet,
        permission: "can_manage_bloodbank_units",
        part: "bloodbank",
      },
      {
        key: "duty",
        path: "duty",
        icon: CalendarClock,
        permission: "can_manage_roster",
        part: "shifts",
      },
      {
        key: "payroll",
        path: "payroll",
        icon: Wallet,
        permission: "can_manage_payroll",
        part: "payroll",
      },
    ],
  },
];

/** One place that leads to everything a hospital can set for itself. */
export function HospitalSetupPage({ facilityId }: { facilityId: string }) {
  const { t } = useTranslation();
  const { facility } = useCurrentFacility();
  const { hasPermission } = usePermissions();
  const isOff = useIsOff();
  const mine = facility?.root_org_permissions ?? [];
  const groups = STEPS.map(({ title, steps }) => ({
    title,
    steps: steps.filter(
      (step) =>
        !(step.part && isOff(step.part)) &&
        hasPermission(step.permission, mine),
    ),
  })).filter(({ steps }) => steps.length);

  // Staff with nothing to set up see the hospital's details instead.
  if (facility && !groups.length)
    return (
      <Navigate
        to="/facility/$facilityId/settings/general"
        params={{ facilityId }}
        replace
      />
    );
  return (
    <div className="mx-auto max-w-5xl space-y-8 pt-4 pb-8 text-foreground">
      <PageHeadTitle title={t("hospital_setup")} />
      <div className="space-y-1">
        <h1 className="text-3xl leading-9 font-bold tracking-tight">
          {t("hospital_setup")}
        </h1>
        <p className="max-w-2xl text-muted-foreground">
          {t("hospital_setup_about")}
        </p>
      </div>
      {groups.map(({ title, steps }) => (
        <section key={title} aria-labelledby={title} className="space-y-3">
          <h2 id={title} className="text-lg font-semibold">
            {t(title)}
          </h2>
          <ul className="grid gap-3 sm:grid-cols-2">
            {steps.map(({ key, path, hash, icon: Icon }) => (
              <li key={key}>
                <Link
                  to={`/facility/${facilityId}/${path}` as string}
                  hash={hash}
                  className="flex h-full items-center gap-4 rounded-lg border bg-card p-4 transition-colors hover:border-primary focus-visible:outline-2 focus-visible:outline-primary"
                >
                  <Icon
                    aria-hidden="true"
                    className="size-6 shrink-0 text-primary"
                  />
                  <span className="min-w-0 grow">
                    <span className="block font-semibold">
                      {t(`setup__${key}`)}
                    </span>
                    <span className="block text-sm text-muted-foreground">
                      {t(`setup_about__${key}`)}
                    </span>
                  </span>
                  <ChevronRight
                    aria-hidden="true"
                    className="size-4 shrink-0 text-muted-foreground"
                  />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
