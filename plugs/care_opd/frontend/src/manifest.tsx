import { Ticket } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import { GiveToken } from "@/components/GiveToken";
import { Button } from "@/components/ui/button";
import { OpdProvider, useOpd, useT } from "@/lib/opd";
import { OpdPage } from "@/pages/OpdPage";

import "./styles.css";

/** CARE leaves the new patient's id here. Read once, so a refresh does not ask again. */
const JUST_REGISTERED = "patient_just_registered";

/** Nothing is shown to someone who does not run the queue. */
function OnlyDesk({ children, onNo }: { children: ReactNode; onNo: () => void }) {
  const may = useOpd().config.can_move;
  useEffect(() => {
    if (!may) onNo();
  }, [may, onNo]);
  return may ? children : null;
}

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
  const [fresh, setFresh] = useState(
    () => sessionStorage.getItem(JUST_REGISTERED) === patient.id,
  );
  useEffect(() => {
    if (fresh) sessionStorage.removeItem(JUST_REGISTERED);
  }, [fresh]);
  const known = {
    name: patient.name,
    phone_number: patient.phone_number,
    partial_id: patient.id.slice(0, 5),
  };
  if (!facilityId) return null;
  return (
    <>
      <Button size="xl" onClick={() => setOpen(true)}>
        <Ticket />
        {t("OPD token and fee")}
      </Button>
      {fresh && !open && (
        <OpdProvider facilityId={facilityId} quiet>
          <OnlyDesk onNo={() => setFresh(false)}>
            <GiveToken known={known} onClose={() => setFresh(false)} />
          </OnlyDesk>
        </OpdProvider>
      )}
      {open && (
        <OpdProvider facilityId={facilityId}>
          <GiveToken
            // As after a phone search: a new patient is not yet open to the reception by id.
            known={known}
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
