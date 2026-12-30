import { Link } from "@tanstack/react-router";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";

import { CaseRow } from "@/components/CaseRow";
import {
  Choice,
  ErrorState,
  Loading,
  PageShell,
  Section,
} from "@/components/Common";
import { RoomsDialog } from "@/components/RoomsDialog";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { theatrePath } from "@/lib/api";
import { dayWindow, formatDay, shiftDay, toDateInput } from "@/lib/format";
import { useApi, useT, useTheatre } from "@/lib/theatre";
import type { CaseSummary, Page, Room } from "@/types";

const LIMIT = 200; // the most CARE's paginator returns at once

export function SchedulePage() {
  const t = useT();
  const { facilityId, config } = useTheatre();
  const [day, setDay] = useState(() => toDateInput(new Date()));
  const [show, setShow] = useState("active");
  const { start, end } = dayWindow(day);
  const window = new URLSearchParams({
    limit: String(LIMIT),
    window_start: start.toISOString(),
    window_end: end.toISOString(),
  });
  const rooms = useApi<Page<Room>>(theatrePath(facilityId, `rooms/?limit=${LIMIT}`));
  const cases = useApi<Page<CaseSummary>>(
    theatrePath(facilityId, `cases/?${window}`),
    { refetchInterval: 60_000 },
  );
  const waiting = useApi<Page<CaseSummary>>(
    theatrePath(facilityId, `cases/?status=requested&limit=${LIMIT}`),
  );
  const error = rooms.error ?? cases.error ?? waiting.error;
  const shown = (cases.data?.results ?? []).filter(
    (item) => show === "all" || item.status !== "cancelled",
  );
  const truncated =
    (cases.data?.count ?? 0) > LIMIT || (waiting.data?.count ?? 0) > LIMIT;

  return (
    <PageShell
      title={t("Theatre schedule")}
      actions={config.permissions.manage_rooms && <RoomsDialog />}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="outline"
          size="icon"
          aria-label={t("Previous day")}
          onClick={() => setDay(shiftDay(day, -1))}
        >
          <ChevronLeft />
        </Button>
        <Input
          type="date"
          className="w-auto"
          aria-label={t("Day")}
          value={day}
          onChange={(event) => event.target.value && setDay(event.target.value)}
        />
        <Button
          variant="outline"
          size="icon"
          aria-label={t("Next day")}
          onClick={() => setDay(shiftDay(day, 1))}
        >
          <ChevronRight />
        </Button>
        <Button variant="outline" onClick={() => setDay(toDateInput(new Date()))}>
          {t("Today")}
        </Button>
        <div className="w-48">
          <Choice
            label={t("Cases shown")}
            value={show}
            onChange={setShow}
            options={{
              active: t("Hide cancelled"),
              all: t("Show cancelled"),
            }}
          />
        </div>
      </div>

      {error && (
        <ErrorState
          error={error}
          retry={() => {
            void rooms.refetch();
            void cases.refetch();
            void waiting.refetch();
          }}
        />
      )}
      {truncated && (
        <Alert>
          <AlertDescription>
            {t("There are more cases than can be shown here.")}
          </AlertDescription>
        </Alert>
      )}
      {rooms.data && cases.data ? (
        <Section title={formatDay(start)}>
          {rooms.data.results.length === 0 && (
            <p className="text-sm text-muted-foreground">
              {config.permissions.manage_rooms
                ? t("No theatres yet. Use Set up theatres to add one.")
                : t("No theatres yet. Ask a facility administrator to add one.")}
            </p>
          )}
          <div className="grid gap-4 @3xl:grid-cols-2 @7xl:grid-cols-3">
            {rooms.data.results
              .filter(
                (room) =>
                  room.is_active || shown.some((c) => c.room?.id === room.id),
              )
              .map((room) => (
                <RoomDay
                  key={room.id}
                  room={room}
                  cases={shown.filter((c) => c.room?.id === room.id)}
                />
              ))}
          </div>
        </Section>
      ) : (
        !error && <Loading />
      )}

      {waiting.data && (
        <Section title={t("Waiting for a slot")}>
          {waiting.data.results.length ? (
            <ul className="divide-y rounded-md border">
              {waiting.data.results.map((item) => (
                <CaseRow key={item.id} item={item} />
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">
              {t("No requests are waiting. Request surgery from the Theatre tab of a patient's encounter.")}{" "}
              <Link
                to={`/facility/${facilityId}/encounters/patients/all`}
                className="text-primary underline"
              >
                {t("Open encounters")}
              </Link>
            </p>
          )}
        </Section>
      )}
    </PageShell>
  );
}

function RoomDay({ room, cases }: { room: Room; cases: CaseSummary[] }) {
  const t = useT();
  return (
    <section aria-label={room.location.name} className="rounded-md border">
      <h3 className="border-b bg-muted-background px-4 py-2 text-base font-semibold">
        {room.location.name}
      </h3>
      {cases.length ? (
        <ul className="divide-y">
          {cases.map((item) => (
            <CaseRow key={item.id} item={item} />
          ))}
        </ul>
      ) : (
        <p className="px-4 py-3 text-sm text-muted-foreground">
          {t("No cases booked")}
        </p>
      )}
    </section>
  );
}
