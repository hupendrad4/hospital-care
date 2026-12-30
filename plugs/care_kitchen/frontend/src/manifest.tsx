import { Utensils } from "lucide-react";
import { lazy } from "react";

import { EncounterDiet } from "@/components/EncounterDiet";
import { KitchenProvider } from "@/lib/kitchen";
import { KitchenPage } from "@/pages/KitchenPage";

import "./styles.css";

function EncounterTab({
  encounter,
}: {
  encounter: { id: string; facility: { id: string } };
}) {
  return (
    <KitchenProvider facilityId={encounter.facility.id}>
      <EncounterDiet key={encounter.id} encounterId={encounter.id} />
    </KitchenProvider>
  );
}

const manifest = {
  plugin: "care_kitchen_fe",
  routes: {
    "/facility/:facilityId/kitchen": ({ facilityId }: Record<string, string>) => (
      <KitchenProvider facilityId={facilityId}>
        <KitchenPage />
      </KitchenProvider>
    ),
  },
  // CARE prefixes this with /facility/<id>/.
  navItems: [
    {
      id: "care_kitchen.main",
      name: "Kitchen",
      url: "kitchen",
      anyPermission: ["can_view_kitchen", "can_manage_kitchen"],
      icon: <Utensils />,
    },
  ],
  encounterTabs: {
    diet: lazy(() => Promise.resolve({ default: EncounterTab })),
  },
};

export default manifest;
