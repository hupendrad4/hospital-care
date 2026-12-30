import { useState } from "react";

import { PageShell } from "@/components/Common";
import { MealListView } from "@/components/MealList";
import { SetupView } from "@/components/Setup";
import { Button } from "@/components/ui/button";
import { useKitchen, useT } from "@/lib/kitchen";

export function KitchenPage() {
  const t = useT();
  const can = useKitchen().config.permissions;
  const tabs = [
    { id: "list", name: t("Meal list"), show: can.view, view: <MealListView /> },
    { id: "setup", name: t("Diets and meal times"), show: can.manage, view: <SetupView /> },
  ].filter((tab) => tab.show);
  const [chosen, setChosen] = useState(tabs[0]?.id);
  return (
    <PageShell title={t("Kitchen")}>
      {!tabs.length && (
        <p className="text-sm">
          {t("You do not have access to the meal list. To set a patient's diet, open the patient's visit and choose Diet.")}
        </p>
      )}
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
      {tabs.find((tab) => tab.id === chosen)?.view}
    </PageShell>
  );
}
