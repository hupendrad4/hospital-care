import { useState } from "react";

import { Attendance } from "@/components/Attendance";
import { Balances } from "@/components/Balances";
import { PageShell, Quiet } from "@/components/Common";
import { Mine } from "@/components/Mine";
import { PayMonth } from "@/components/PayMonth";
import { PaySetup } from "@/components/PaySetup";
import { PayslipView } from "@/components/PayslipView";
import { Button } from "@/components/ui/button";
import { usePayroll, useT } from "@/lib/payroll";
import type { Slip } from "@/types";

export function PayrollPage() {
  const t = useT();
  const { config } = usePayroll();
  const can = config.permissions;
  const [month, setMonth] = useState(config.today.slice(0, 7));
  const [slip, setSlip] = useState<Slip | null>(null);
  const pay = can.view || can.manage;
  const tabs = [
    { id: "mine", name: t("My days and pay"), show: can.own, view: <Mine onOpen={setSlip} /> },
    { id: "day", name: t("Attendance"), show: can.mark, view: <Attendance /> },
    { id: "leave", name: t("Leave left"), show: can.leave, view: <Balances /> },
    {
      id: "pay",
      name: t("Monthly pay"),
      show: pay,
      view: <PayMonth month={month} onMonth={setMonth} onOpen={setSlip} />,
    },
    { id: "setup", name: t("Pay settings"), show: pay, view: <PaySetup /> },
  ].filter((tab) => tab.show);
  const [chosen, setChosen] = useState(tabs[0]?.id);
  if (slip)
    return (
      <PayslipView
        slip={slip}
        month={slip.month ?? month}
        onClose={() => setSlip(null)}
      />
    );
  return (
    <PageShell title={t("Attendance and pay")}>
      {tabs.length > 1 && (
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
      )}
      {tabs.find((tab) => tab.id === chosen)?.view ?? (
        <Quiet>{t("There is nothing for you here.")}</Quiet>
      )}
    </PageShell>
  );
}
