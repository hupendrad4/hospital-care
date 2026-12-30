import { useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, Section } from "@/components/Common";
import { LeaveForm, LeaveLine } from "@/components/LeaveForm";
import { Button } from "@/components/ui/button";
import { shiftsPath } from "@/lib/api";
import { formatDay, formatTime } from "@/lib/format";
import { colorOf } from "@/lib/roster";
import { useApi, useShifts, useT, useWrite } from "@/lib/shifts";
import { cn } from "@/lib/utils";
import type { Duty, Leave } from "@/types";

export function Mine() {
  const t = useT();
  const { facilityId, config } = useShifts();
  const [asking, setAsking] = useState(false);
  const mine = useApi<{ duties: Duty[]; leave: Leave[] }>(
    shiftsPath(facilityId, "mine/"),
  );
  const cancel = useWrite(
    (id: string) => ({ path: `leave/${id}/cancel/` }),
    () => toast.success(t("Leave cancelled")),
  );
  if (mine.error)
    return <ErrorState error={mine.error} retry={() => void mine.refetch()} />;
  if (!mine.data) return <Loading />;
  return (
    <div className="grid items-start gap-6 @4xl:grid-cols-2">
      <Section title={t("My next shifts")}>
        {mine.data.duties.length ? (
          <ul className="flex flex-col gap-2">
            {mine.data.duties.map((duty) => (
              <li
                key={duty.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-card p-3 text-sm"
              >
                <span>
                  <b className="font-semibold">
                    {duty.day === config.today ? t("Today") : formatDay(duty.start)}
                  </b>
                  <span className="block text-muted-foreground">
                    {formatTime(duty.start)} – {formatTime(duty.end)}
                    {duty.location && ` · ${duty.location.name}`}
                  </span>
                </span>
                <span className={cn("rounded border px-2 py-0.5", colorOf(duty.color))}>
                  {duty.name}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="rounded-lg border p-6 text-center text-sm text-muted-foreground">
            {t("No shifts have been published for you yet.")}
          </p>
        )}
      </Section>
      <Section
        title={t("My leave")}
        actions={
          <Button size="sm" onClick={() => setAsking(true)}>
            {t("Ask for leave")}
          </Button>
        }
      >
        {mine.data.leave.length ? (
          <ul className="flex flex-col gap-2">
            {mine.data.leave.map((leave) => (
              <LeaveLine key={leave.id} leave={leave}>
                {["requested", "approved"].includes(leave.status) &&
                  leave.last >= config.today && (
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={cancel.isPending}
                      onClick={() => cancel.mutate(leave.id)}
                    >
                      {t("Cancel leave")}
                    </Button>
                  )}
              </LeaveLine>
            ))}
          </ul>
        ) : (
          <p className="rounded-lg border p-6 text-center text-sm text-muted-foreground">
            {t("You have not asked for leave.")}
          </p>
        )}
      </Section>
      {asking && <LeaveForm onClose={() => setAsking(false)} />}
    </div>
  );
}
