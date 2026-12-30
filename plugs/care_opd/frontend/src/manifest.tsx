import { Ticket } from "lucide-react";
import { useState } from "react";

import { GiveToken } from "@/components/GiveToken";
import { Button } from "@/components/ui/button";
import { OpdProvider, useT } from "@/lib/opd";
import { OpdPage } from "@/pages/OpdPage";

import "./styles.css";

/** On a patient's own page, also right after a new patient is added. */
function PatientToken({
  patient,
  facilityId,
}: {
  patient: { id: string; name: string; phone_number: string };
  facilityId?: string;
}) {
  const t = useT();
  const [open, setOpen] = useState(false);
  if (!facilityId) return null;
  return (
    <>
      <Button size="xl" onClick={() => setOpen(true)}>
        <Ticket />
        {t("Give OPD token")}
      </Button>
      {open && (
        <OpdProvider facilityId={facilityId}>
          <GiveToken
            // As after a phone search: a new patient is not yet open to the reception by id.
            known={{
              name: patient.name,
              phone_number: patient.phone_number,
              partial_id: patient.id.slice(0, 5),
            }}
            onClose={() => setOpen(false)}
          />
        </OpdProvider>
      )}
    </>
  );
}

const manifest = {
  plugin: "care_opd_fe",
  routes: {
    "/facility/:facilityId/opd": ({ facilityId }: Record<string, string>) => (
      <OpdProvider facilityId={facilityId}>
        <OpdPage />
      </OpdProvider>
    ),
  },
  components: { PatientHomeQuickActions: PatientToken },
  // CARE prefixes this with /facility/<id>/.
  navItems: [
    {
      id: "care_opd.main",
      name: "OPD today",
      url: "opd",
      first: true,
      anyPermission: ["can_list_token", "can_manage_opd_screen"],
      icon: <Ticket />,
    },
  ],
};

export default manifest;
