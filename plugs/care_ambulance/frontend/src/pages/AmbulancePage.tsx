import { useState } from "react";

import { Board } from "@/components/Board";
import { PageShell } from "@/components/Common";
import { HistoryView } from "@/components/HistoryView";
import { Mine } from "@/components/Mine";
import { Settings } from "@/components/Settings";
import { Button } from "@/components/ui/button";
import { useAmbulance, useT } from "@/lib/ambulance";

export function AmbulancePage() {
  const t = useT();
  const can = useAmbulance().config.permissions;
  const tabs = [
    { id: "board", name: t("Board"), show: can.view, view: <Board /> },
    { id: "mine", name: t("My trips"), show: can.own, view: <Mine /> },
    { id: "history", name: t("History"), show: can.run, view: <HistoryView /> },
    { id: "settings", name: t("Settings"), show: can.manage, view: <Settings /> },
  ].filter((tab) => tab.show);
  // Crew come here for their own trip; the desk for the board.
  const [chosen, setChosen] = useState(can.own && !can.run ? "mine" : tabs[0]?.id);
  return (
    <PageShell title={t("Ambulance")}>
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
