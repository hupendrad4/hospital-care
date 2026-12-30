import { Ambulance } from "lucide-react";

import { AmbulanceProvider } from "@/lib/ambulance";
import { AmbulancePage } from "@/pages/AmbulancePage";

import "./styles.css";

const manifest = {
  plugin: "care_ambulance_fe",
  routes: {
    "/facility/:facilityId/ambulance": ({ facilityId }: Record<string, string>) => (
      <AmbulanceProvider facilityId={facilityId}>
        <AmbulancePage />
      </AmbulanceProvider>
    ),
  },
  // CARE prefixes this with /facility/<id>/.
  navItems: [
    {
      id: "care_ambulance.main",
      name: "Ambulance",
      url: "ambulance",
      anyPermission: [
        "can_view_ambulance",
        "can_run_ambulance_desk",
        "can_manage_ambulance",
      ],
      icon: <Ambulance />,
    },
  ],
};

export default manifest;
