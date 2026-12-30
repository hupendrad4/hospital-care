import { BedDouble } from "lucide-react";
import { lazy } from "react";

import { EncounterBed, type EncounterInfo } from "@/components/EncounterBed";
import { AdmissionBedPicker, EncounterBedSheet } from "@/components/HostSlots";
import { BedsProvider } from "@/lib/beds";
import { BoardPage } from "@/pages/BoardPage";
import { SetupPage } from "@/pages/SetupPage";

import "./styles.css";

function EncounterTab({ encounter }: { encounter: EncounterInfo }) {
  return (
    <BedsProvider facilityId={encounter.facility.id}>
      <EncounterBed encounter={encounter} />
    </BedsProvider>
  );
}

type Params = Record<string, string>;

const manifest = {
  plugin: "care_beds_fe",
  routes: {
    "/facility/:facilityId/beds": ({ facilityId }: Params) => (
      <BedsProvider facilityId={facilityId}>
        <BoardPage />
      </BedsProvider>
    ),
    "/facility/:facilityId/beds/setup": ({ facilityId }: Params) => (
      <BedsProvider facilityId={facilityId}>
        <SetupPage />
      </BedsProvider>
    ),
  },
  // CARE prefixes this with /facility/<id>/ and cannot hide it by permission.
  navItems: [
    { id: "care_beds.board", name: "Beds", url: "beds", anyPermission: ["can_view_bed_board"],
      icon: <BedDouble /> },
  ],
  encounterTabs: {
    beds: lazy(() => Promise.resolve({ default: EncounterTab })),
  },
  components: { AdmissionBedPicker, EncounterBedSheet },
};

export default manifest;
