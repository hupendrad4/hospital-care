import { Phone } from "lucide-react";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { useT } from "@/lib/ambulance";
import { formatDateTime, formatDay, formatTime } from "@/lib/format";
import {
  duration,
  isFull,
  minutesBetween,
  STATUS,
  STEPS,
  TRIP_KIND,
  URGENCY,
} from "@/lib/trips";
import { cn } from "@/lib/utils";
import type { FullTrip, Trip } from "@/types";

export function TripCard({
  trip,
  now,
  children,
}: {
  trip: Trip | FullTrip;
  /** The server's time, for how long someone has waited. */
  now?: string;
  children?: ReactNode;
}) {
  const t = useT();
  const { text, badge, edge } = URGENCY[trip.urgency];
  const crew = [trip.driver?.name, trip.helper?.name].filter(Boolean).join(", ");
  return (
    <li
      className={cn(
        "flex flex-col gap-2 rounded-lg border border-l-4 bg-card p-3 text-sm",
        edge,
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant={badge}>{t(text)}</Badge>
        <span className="font-semibold">{t(TRIP_KIND[trip.kind])}</span>
        <span className="text-muted-foreground">{t(STATUS[trip.status])}</span>
        {trip.late && <Badge variant="destructive">{t("Should be back by now")}</Badge>}
      </div>
      {isFull(trip) ? (
        <>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
            <dt className="text-muted-foreground">{t("From")}</dt>
            <dd className="font-medium break-words">{trip.pickup}</dd>
            <dt className="text-muted-foreground">{t("To")}</dt>
            <dd className="font-medium break-words">{trip.drop}</dd>
            {trip.patient_name && (
              <>
                <dt className="text-muted-foreground">{t("Patient")}</dt>
                <dd className="break-words">{trip.patient_name}</dd>
              </>
            )}
            <dt className="text-muted-foreground">{t("Caller")}</dt>
            <dd className="break-words">
              {trip.caller_name}{" "}
              <a
                className="inline-flex items-center gap-1 text-blue-700 underline dark:text-blue-400"
                href={`tel:${trip.caller_phone.replaceAll(/[^+\d]/g, "")}`}
              >
                <Phone aria-hidden className="size-3" />
                {trip.caller_phone}
              </a>
            </dd>
            {trip.reason && (
              <>
                <dt className="text-muted-foreground">{t("Reason")}</dt>
                <dd className="break-words">{trip.reason}</dd>
              </>
            )}
          </dl>
        </>
      ) : (
        <p className="text-muted-foreground">
          {t("Names and places are only shown to the ambulance desk and this crew.")}
        </p>
      )}
      <p>
        {trip.ahead ? (
          <b>{t("Wanted {{when}}", { when: formatDateTime(trip.wanted_at) })}</b>
        ) : (
          t("Called at {{time}}", { time: formatTime(trip.times.requested!) })
        )}
        {now && trip.status === "requested" && trip.waiting_since && trip.waiting_since < now && (
          <b>
            {" · "}
            {t("Waiting {{time}}", {
              time: duration(minutesBetween(trip.waiting_since, now)),
            })}
          </b>
        )}
        {trip.response_minutes !== null && (
          <>
            {" · "}
            {t("Reached the patient in {{time}}", {
              time: duration(trip.response_minutes),
            })}
          </>
        )}
      </p>
      {trip.vehicle && (
        <p>
          <b>{trip.vehicle.registration}</b>
          {crew && ` · ${crew}`}
          {trip.until && ["assigned", "left", "reached", "picked_up", "arrived"].includes(trip.status) && (
            <>
              {" · "}
              {trip.status === "assigned" && trip.ahead && trip.start
                ? `${formatDay(trip.start)}, ${formatTime(trip.start)} – ${formatTime(trip.until)}`
                : t("Back by {{time}}", { time: formatTime(trip.until) })}
            </>
          )}
        </p>
      )}
      {trip.vehicle && <Progress trip={trip} />}
      {children && <div className="mt-1 flex flex-wrap gap-2">{children}</div>}
    </li>
  );
}

function Progress({ trip }: { trip: Trip | FullTrip }) {
  const t = useT();
  const done = STEPS.filter((step) => trip.times[step]);
  return (
    <ol className="flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
      {done.map((step) => (
        <li key={step}>
          {t(STATUS[step])} {formatTime(trip.times[step]!)}
        </li>
      ))}
    </ol>
  );
}
