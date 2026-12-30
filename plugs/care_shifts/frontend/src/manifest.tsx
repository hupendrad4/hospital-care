import { CalendarClock } from "lucide-react";

import { ShiftsProvider } from "@/lib/shifts";
import { DutyPage } from "@/pages/DutyPage";

import "./styles.css";

const manifest = {
  plugin: "care_shifts_fe",
  routes: {
    "/facility/:facilityId/duty": ({ facilityId }: Record<string, string>) => (
      <ShiftsProvider facilityId={facilityId}>
        <DutyPage />
      </ShiftsProvider>
    ),
  },
  // CARE prefixes this with /facility/<id>/ and cannot hide it by permission.
  navItems: [
    {
      id: "care_shifts.duty",
      name: "Staff duty",
      url: "duty",
      icon: <CalendarClock />,
    },
  ],
};

export default manifest;
