import { Droplets } from "lucide-react";
import { lazy } from "react";

import { EncounterBlood } from "@/components/EncounterBlood";
import { BloodbankProvider } from "@/lib/bloodbank";
import { BloodbankPage } from "@/pages/BloodbankPage";
import { RequestPage } from "@/pages/RequestPage";
import { UnitPage } from "@/pages/UnitPage";

import "./styles.css";

interface EncounterTabProps {
  encounter: { id: string; status: string; facility: { id: string } };
}

function EncounterTab({ encounter }: EncounterTabProps) {
  return (
    <BloodbankProvider facilityId={encounter.facility.id}>
      <EncounterBlood encounter={encounter} />
    </BloodbankProvider>
  );
}

type Params = Record<string, string>;

const manifest = {
  plugin: "care_bloodbank_fe",
  routes: {
    "/facility/:facilityId/blood-bank": ({ facilityId }: Params) => (
      <BloodbankProvider facilityId={facilityId}>
        <BloodbankPage />
      </BloodbankProvider>
    ),
    "/facility/:facilityId/blood-bank/units/:unitId": ({ facilityId, unitId }: Params) => (
      <BloodbankProvider facilityId={facilityId}>
        <UnitPage key={unitId} unitId={unitId} />
      </BloodbankProvider>
    ),
    "/facility/:facilityId/blood-bank/requests/:requestId": ({
      facilityId,
      requestId,
    }: Params) => (
      <BloodbankProvider facilityId={facilityId}>
        <RequestPage key={requestId} requestId={requestId} />
      </BloodbankProvider>
    ),
  },
  // CARE prefixes this with /facility/<id>/.
  navItems: [
    {
      id: "care_bloodbank.main",
      name: "Blood bank",
      url: "blood-bank",
      anyPermission: [
        "can_view_bloodbank",
        "can_manage_bloodbank_units",
        "can_confirm_bloodbank_checks",
        "can_request_bloodbank_blood",
        "can_setup_bloodbank",
      ],
      icon: <Droplets />,
    },
  ],
  encounterTabs: {
    blood: lazy(() => Promise.resolve({ default: EncounterTab })),
  },
};

export default manifest;
