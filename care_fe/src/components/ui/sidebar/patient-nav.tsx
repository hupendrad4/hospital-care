import { TFunction } from "i18next";
import { ReceiptText } from "lucide-react";
import { useTranslation } from "react-i18next";

import CareIcon from "@/CAREUI/icons/CareIcon";

import { FacilitySidebarIcon } from "@/components/ui/sidebar/facility/facility-sidebar-icon";
import { NavMain, NavigationLink } from "@/components/ui/sidebar/nav-main";

import { usePatientContext } from "@/hooks/usePatientUser";

import { useIsOff } from "@/features";
import { PublicPatientRead } from "@/types/emr/patient/patient";

function generatePatientLinks(
  selectedUser: PublicPatientRead | null,
  t: TFunction,
  isOff: (part: string) => boolean,
): NavigationLink[] {
  if (!selectedUser) return [];

  return [
    {
      id: "patient.home",
      name: t("home"),
      url: "/patient/home",
      icon: <FacilitySidebarIcon name="overview" />,
    },
    {
      id: "patient.visits",
      name: t("visits"),
      url: "/patient/visits",
      icon: <FacilitySidebarIcon name="calendarCheck" />,
    },
    {
      id: "patient.records",
      name: t("records"),
      url: "/patient/records",
      icon: (
        <CareIcon
          icon="d-folder"
          className="size-4! shrink-0 text-soft-foreground in-data-[active=true]:text-primary"
        />
      ),
    },
    {
      id: "patient.bills",
      name: t("my_bills"),
      url: "/patient/bills",
      visibility: !(isOff("books") && isOff("insurance")),
      icon: (
        <ReceiptText className="size-4! shrink-0 text-soft-foreground in-data-[active=true]:text-primary" />
      ),
    },
    {
      id: "patient.nearby_facilities",
      name: t("nearby_facilities"),
      url: "/facilities",
      icon: <FacilitySidebarIcon name="locations" />,
    },
  ];
}

export function usePatientLinks() {
  const { t } = useTranslation();
  const selectedPatient = usePatientContext()?.selectedPatient ?? null;
  const isOff = useIsOff();
  return generatePatientLinks(selectedPatient, t, isOff).filter(
    ({ visibility }) => visibility !== false,
  );
}

export function PatientNav() {
  const { t } = useTranslation();
  return <NavMain label={t("patient_care")} links={usePatientLinks()} />;
}
