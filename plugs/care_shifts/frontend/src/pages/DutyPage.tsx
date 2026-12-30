import { useState } from "react";

import { PageShell } from "@/components/Common";
import { LeaveDesk } from "@/components/LeaveDesk";
import { Mine } from "@/components/Mine";
import { Setup } from "@/components/Setup";
import { Today } from "@/components/Today";
import { WeekView } from "@/components/WeekView";
import { Button } from "@/components/ui/button";
import { useShifts, useT } from "@/lib/shifts";

export function DutyPage() {
  const t = useT();
  const can = useShifts().config.permissions;
  const tabs = [
    { id: "mine", name: t("My shifts"), show: can.own, view: <Mine /> },
    { id: "today", name: t("On duty now"), show: can.view, view: <Today /> },
    { id: "week", name: t("Week"), show: can.view, view: <WeekView /> },
    { id: "leave", name: t("Leave requests"), show: can.decide, view: <LeaveDesk /> },
    { id: "setup", name: t("Shift settings"), show: can.manage, view: <Setup /> },
  ].filter((tab) => tab.show);
  // Planners come here to plan; everyone else to see their own shifts.
  const [chosen, setChosen] = useState(can.manage ? "week" : tabs[0].id);
  return (
    <PageShell title={t("Staff duty")}>
      <div role="group" aria-label={t("View")} className="flex flex-wrap gap-2">
        {tabs.map((tab) => (
          <Button
            key={tab.id}
            variant={chosen === tab.id ? "default" : "outline"}
            aria-pressed={chosen === tab.id}
            onClick={() => setChosen(tab.id)}
          >
            {tab.name}
          </Button>
        ))}
      </div>
      {tabs.find((tab) => tab.id === chosen)?.view}
    </PageShell>
  );
}
