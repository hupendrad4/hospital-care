import { Link } from "@tanstack/react-router";

import { StatusBadge } from "@/components/Common";
import { Badge } from "@/components/ui/badge";
import { formatDateTime, formatTime, userName } from "@/lib/format";
import { LATERALITY, PRIORITY } from "@/lib/labels";
import { useT, useTheatre } from "@/lib/theatre";
import { cn } from "@/lib/utils";
import type { CaseSummary } from "@/types";

export function CaseRow({
  item,
  showDate = false,
}: {
  item: CaseSummary;
  showDate?: boolean;
}) {
  const t = useT();
  const { facilityId } = useTheatre();
  return (
    <li>
      <Link
        to={`/facility/${facilityId}/theatre/cases/${item.id}`}
        className="flex min-h-11 flex-col gap-1 px-4 py-3 hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
      >
        <span className="flex flex-wrap items-center gap-2 text-sm">
          {item.scheduled_start && item.scheduled_end && (
            <span className="font-semibold tabular-nums">
              {(showDate ? formatDateTime : formatTime)(item.scheduled_start)} –{" "}
              {formatTime(item.scheduled_end)}
            </span>
          )}
          <StatusBadge status={item.status} />
          {item.priority !== "elective" && (
            <Badge variant={item.priority === "emergency" ? "destructive" : "orange"}>
              {t(PRIORITY[item.priority])}
            </Badge>
          )}
        </span>
        <span className="line-clamp-2 text-base font-medium">
          {item.patient.name}
        </span>
        <span
          className={cn(
            "text-sm text-muted-foreground",
            item.status === "cancelled" && "line-through",
          )}
        >
          {item.procedure_name}
          {item.laterality !== "not_applicable" &&
            ` · ${t(LATERALITY[item.laterality])}`}
          {` · ${userName(item.surgeon)}`}
        </span>
      </Link>
    </li>
  );
}
