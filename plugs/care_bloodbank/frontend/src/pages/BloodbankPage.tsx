import { useState } from "react";

import { PageShell } from "@/components/Common";
import { Donors } from "@/components/Donors";
import { GivenOut } from "@/components/GivenOut";
import { Report } from "@/components/Report";
import { Requests } from "@/components/Requests";
import { Settings } from "@/components/Settings";
import { Stock } from "@/components/Stock";
import { Button } from "@/components/ui/button";
import { useBloodbank, useT } from "@/lib/bloodbank";

export function BloodbankPage() {
  const t = useT();
  const can = useBloodbank().config.permissions;
  const bank = can.manage || can.confirm;
  const tabs = [
    { id: "stock", name: t("Stock"), show: can.view || bank, view: <Stock /> },
    { id: "requests", name: t("Requests"), show: bank || can.request, view: <Requests /> },
    { id: "out", name: t("Given out"), show: bank, view: <GivenOut /> },
    { id: "donors", name: t("Donors"), show: can.manage, view: <Donors /> },
    { id: "report", name: t("Report"), show: bank || can.setup, view: <Report /> },
    { id: "settings", name: t("Settings"), show: can.setup, view: <Settings /> },
  ].filter((tab) => tab.show);
  const [chosen, setChosen] = useState(tabs[0]?.id);
  return (
    <PageShell title={t("Blood bank")}>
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
      {tabs.find((tab) => tab.id === chosen)?.view ?? (
        <p className="text-sm">{t("Open a patient's visit and choose Blood.")}</p>
      )}
    </PageShell>
  );
}
