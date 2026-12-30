import { Scissors } from "lucide-react";
import { lazy } from "react";

import { EncounterTheatre } from "@/components/EncounterTheatre";
import { TheatreProvider } from "@/lib/theatre";
import { CaseForm, EditCasePage } from "@/pages/CaseFormPage";
import { CasePage } from "@/pages/CasePage";
import { SchedulePage } from "@/pages/SchedulePage";

import "./styles.css";

interface EncounterTabProps {
  encounter: { id: string; status: string; facility: { id: string } };
}

function EncounterTab({ encounter }: EncounterTabProps) {
  return (
    <TheatreProvider facilityId={encounter.facility.id}>
      <EncounterTheatre encounter={encounter} />
    </TheatreProvider>
  );
}

type Params = Record<string, string>;

const manifest = {
  plugin: "care_theatre_fe",
  routes: {
    "/facility/:facilityId/theatre": ({ facilityId }: Params) => (
      <TheatreProvider facilityId={facilityId}>
        <SchedulePage />
      </TheatreProvider>
    ),
    "/facility/:facilityId/theatre/new/:encounterId": ({
      facilityId,
      encounterId,
    }: Params) => (
      <TheatreProvider facilityId={facilityId}>
        <CaseForm key={encounterId} encounterId={encounterId} />
      </TheatreProvider>
    ),
    "/facility/:facilityId/theatre/cases/:caseId": ({
      facilityId,
      caseId,
    }: Params) => (
      <TheatreProvider facilityId={facilityId}>
        <CasePage key={caseId} caseId={caseId} />
      </TheatreProvider>
    ),
    "/facility/:facilityId/theatre/cases/:caseId/edit": ({
      facilityId,
      caseId,
    }: Params) => (
      <TheatreProvider facilityId={facilityId}>
        <EditCasePage key={caseId} caseId={caseId} />
      </TheatreProvider>
    ),
  },
  // CARE prefixes this with /facility/<id>/ and cannot hide it by permission.
  navItems: [
    {
      id: "care_theatre.schedule",
      name: "Theatre",
      url: "theatre",
      anyPermission: ["can_read_theatre_schedule"],
      icon: <Scissors />,
    },
  ],
  encounterTabs: {
    theatre: lazy(() => Promise.resolve({ default: EncounterTab })),
  },
};

export default manifest;
