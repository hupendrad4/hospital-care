import { useState } from "react";

import { PageShell } from "@/components/Common";
import { ScreensView } from "@/components/ScreensView";
import { TodayView } from "@/components/TodayView";
import { Button } from "@/components/ui/button";
import { useOpd, useT } from "@/lib/opd";

export function OpdPage() {
  const t = useT();
  const { config } = useOpd();
  const [screens, setScreens] = useState(false);
  return (
    <PageShell
      title={screens ? t("TV and rooms") : t("OPD today")}
      actions={
        config.manage && (
          <Button size="lg" variant="outline" onClick={() => setScreens(!screens)}>
            {screens ? t("Back to OPD today") : t("TV and rooms")}
          </Button>
        )
      }
    >
      {screens ? <ScreensView /> : <TodayView />}
    </PageShell>
  );
}
