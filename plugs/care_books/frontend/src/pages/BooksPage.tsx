import { useState } from "react";

import { CashBook } from "@/components/CashBook";
import { PageShell } from "@/components/Common";
import { Expenses } from "@/components/Expenses";
import { Gst } from "@/components/Gst";
import { Ledger } from "@/components/Ledger";
import { Month } from "@/components/Month";
import { Online } from "@/components/Online";
import { Settings } from "@/components/Settings";
import { Suppliers } from "@/components/Suppliers";
import { Button } from "@/components/ui/button";
import { useBooks, useT } from "@/lib/books";

export function BooksPage() {
  const t = useT();
  const can = useBooks().config.permissions;
  const tabs = [
    { id: "month", name: t("Month"), show: can.view, view: <Month /> },
    {
      id: "expenses",
      name: t("Expenses"),
      show: can.view || can.enter || can.approve,
      view: <Expenses />,
    },
    {
      id: "cash",
      name: t("Cash book"),
      show: can.view || can.close,
      view: <CashBook />,
    },
    {
      id: "suppliers",
      name: t("Suppliers"),
      show: can.view || can.enter,
      view: <Suppliers />,
    },
    { id: "ledger", name: t("Full accounts"), show: can.view, view: <Ledger /> },
    { id: "gst", name: t("GST"), show: can.view, view: <Gst /> },
    { id: "online", name: t("Online payments"), show: can.view, view: <Online /> },
    { id: "settings", name: t("Accounts settings"), show: can.manage, view: <Settings /> },
  ].filter((tab) => tab.show);
  // Another page can open one tab: …/books#settings.
  const [chosen, setChosen] = useState(
    () =>
      (tabs.find((tab) => tab.id === window.location.hash.slice(1)) ?? tabs[0])?.id,
  );
  return (
    <PageShell title={t("Accounts")}>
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
