import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { formatDay, formatTime } from "@/lib/format";
import { noLeaving, STATES } from "@/lib/pay";
import { useT } from "@/lib/payroll";
import type { Duty } from "@/types";

/** One shift and what happened on it. */
export function DutyLine({
  duty,
  now,
  showDay,
  showName,
  children,
}: {
  duty: Duty;
  now: string;
  showDay?: boolean;
  showName?: boolean;
  children?: ReactNode;
}) {
  const t = useT();
  const state = STATES[duty.state];
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-card p-3 text-sm">
      <div className="flex min-w-48 grow flex-col gap-1">
        <b className="font-semibold">
          {[showName && duty.user.name, showDay && formatDay(duty.start)]
            .filter(Boolean)
            .join(" · ") || duty.shift}
        </b>
        <span className="text-muted-foreground">
          {duty.shift}, {formatTime(duty.start)} – {formatTime(duty.end)}
          {duty.location && (showDay || !showName) && ` · ${duty.location.name}`}
        </span>
        {duty.arrived_at && (
          <span className="text-muted-foreground">
            {t("Arrived {{time}}", { time: formatTime(duty.arrived_at) })}
            {duty.left_at &&
              `, ${t("left {{time}}", { time: formatTime(duty.left_at) })}`}
          </span>
        )}
        {noLeaving(duty, now) && (
          <span className="text-muted-foreground">
            {t("Did not press I am leaving. Counts as present.")}
          </span>
        )}
        {duty.marked_by && (
          <span className="text-muted-foreground">
            {t("Marked by {{name}}: {{reason}}", {
              name: duty.marked_by,
              reason: duty.reason,
            })}
          </span>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant={state.tone}>{t(state.name)}</Badge>
        {duty.late && <Badge variant="amber">{t("Late")}</Badge>}
        {duty.left_early && <Badge variant="amber">{t("Left early")}</Badge>}
        {children}
      </div>
    </li>
  );
}
