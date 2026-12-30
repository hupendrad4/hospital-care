import { ErrorState, Loading } from "@/components/Common";
import { Badge } from "@/components/ui/badge";
import { shiftsPath } from "@/lib/api";
import { formatDateTime, formatTime } from "@/lib/format";
import { colorOf } from "@/lib/roster";
import { useApi, useShifts, useT } from "@/lib/shifts";
import { cn } from "@/lib/utils";
import type { Room, StaffDuty } from "@/types";

export function Today() {
  const t = useT();
  const { facilityId } = useShifts();
  // Someone may leave this open on a wall screen.
  const today = useApi<{ now: string; places: Room[] }>(
    shiftsPath(facilityId, "today/"),
    { refetchInterval: 60_000 },
  );
  if (today.error)
    return <ErrorState error={today.error} retry={() => void today.refetch()} />;
  if (!today.data) return <Loading />;
  const { now, places } = today.data;
  return (
    <>
      <p className="text-sm text-muted-foreground">
        {t("Planned from the published roster at {{time}}. It does not show who has arrived.", {
          time: formatDateTime(now),
        })}
      </p>
      {!places.length && (
        <p className="rounded-lg border p-8 text-center text-sm">
          {t("Nobody is on the roster now or in the next 12 hours.")}
        </p>
      )}
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,20rem),1fr))] gap-3">
        {places.map((room) => (
          <li
            key={room.location?.id ?? "none"}
            className="flex flex-col gap-3 rounded-lg border bg-card p-4"
          >
            <h2 className="text-base leading-6 font-semibold">
              {room.location?.name ?? t("No ward")}
            </h2>
            {room.needs.map((need) => (
              <p key={need.name}>
                <Badge variant={need.planned < need.minimum ? "danger" : "green"}>
                  {t("{{shift}}: {{planned}} of {{minimum}} people", {
                    shift: need.name,
                    planned: need.planned,
                    minimum: need.minimum,
                  })}
                </Badge>
              </p>
            ))}
            {room.now.length ? (
              <People duties={room.now} time={(d) => t("until {{time}}", { time: formatTime(d.end) })} />
            ) : (
              <p className="text-sm text-muted-foreground">{t("Nobody now")}</p>
            )}
            {room.next.length > 0 && (
              <div className="border-t pt-3">
                <p className="mb-2 text-sm font-medium text-muted-foreground">
                  {t("Next")}
                </p>
                <People duties={room.next} time={(d) => t("from {{time}}", { time: formatTime(d.start) })} />
              </div>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}

function People({
  duties,
  time,
}: {
  duties: StaffDuty[];
  time: (duty: StaffDuty) => string;
}) {
  return (
    <ul className="flex flex-col gap-2 text-sm">
      {duties.map((duty) => (
        <li key={duty.id} className="flex items-center justify-between gap-2">
          <span className="min-w-0 font-medium [overflow-wrap:anywhere]">
            {duty.user.name}
          </span>
          <span className="flex shrink-0 items-center gap-2 text-muted-foreground">
            {time(duty)}
            <span className={cn("rounded border px-1.5 py-0.5 text-xs", colorOf(duty.color))}>
              {duty.name}
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}
