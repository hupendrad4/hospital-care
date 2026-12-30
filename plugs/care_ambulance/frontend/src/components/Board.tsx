import { useState } from "react";

import { AssignDialog } from "@/components/AssignDialog";
import { CallDialog } from "@/components/CallDialog";
import { ErrorState, Loading, Section } from "@/components/Common";
import { StepButton } from "@/components/StepButton";
import { TripCard } from "@/components/TripCard";
import { TripDialog } from "@/components/TripDialog";
import { VehicleDialog } from "@/components/VehicleDialog";
import { Button } from "@/components/ui/button";
import { useAmbulance, useApi, useT } from "@/lib/ambulance";
import { ambulancePath } from "@/lib/api";
import { formatDay, formatTime } from "@/lib/format";
import {
  isFull,
  PAPER,
  STATUS,
  TILE,
  TILES,
  tileState,
  VEHICLE_KIND,
} from "@/lib/trips";
import { cn } from "@/lib/utils";
import type { Board as BoardData, BoardVehicle, FullTrip, Trip } from "@/types";

const EVERY = 10_000;

export function Board() {
  const t = useT();
  const { facilityId, config } = useAmbulance();
  const [open, setOpen] = useState<
    | { what: "new" }
    | { what: "assign" | "correct"; trip: FullTrip }
    | { what: "trip" | "vehicle"; id: string }
    | null
  >(null);
  const board = useApi<BoardData>(ambulancePath(facilityId, "board/"), {
    refetchInterval: EVERY,
  });
  const close = () => setOpen(null);
  const data = board.data;
  if (!data)
    return board.error ? (
      <ErrorState error={board.error} retry={() => void board.refetch()} />
    ) : (
      <Loading />
    );
  const list = (trips: (Trip | FullTrip)[], none: string) =>
    trips.length ? (
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,20rem),1fr))] gap-3">
        {trips.map((trip) => (
          <TripCard key={trip.id} trip={trip} now={data.now}>
            {config.permissions.run && isFull(trip) && (
              <>
                {trip.status === "requested" ? (
                  <Button onClick={() => setOpen({ what: "assign", trip })}>
                    {t("Assign a vehicle")}
                  </Button>
                ) : (
                  <StepButton trip={trip} />
                )}
                {trip.status === "assigned" && (
                  <Button
                    variant="outline"
                    onClick={() => setOpen({ what: "assign", trip })}
                  >
                    {t("Change")}
                  </Button>
                )}
                <Button
                  variant="outline"
                  onClick={() => setOpen({ what: "correct", trip })}
                >
                  {t("Correct the call")}
                </Button>
                <Button
                  variant="outline"
                  onClick={() => setOpen({ what: "trip", id: trip.id })}
                >
                  {t("Details")}
                </Button>
              </>
            )}
          </TripCard>
        ))}
      </ul>
    ) : (
      <p className="rounded-md border p-4 text-sm text-muted-foreground">{none}</p>
    );
  const vehicle =
    open?.what === "vehicle" && data.vehicles.find((item) => item.id === open.id);
  return (
    <>
      {board.error && (
        <ErrorState
          error={new Error(t("The board is not up to date. Check the connection."))}
          retry={() => void board.refetch()}
        />
      )}
      <Section
        title={t("Waiting calls ({{number}})", { number: data.waiting.length })}
        actions={
          config.permissions.run && (
            <Button onClick={() => setOpen({ what: "new" })}>{t("New call")}</Button>
          )
        }
      >
        {list(data.waiting, t("No one is waiting for an ambulance."))}
      </Section>
      <Section title={t("Trips under way ({{number}})", { number: data.active.length })}>
        {list(data.active, t("No trips under way."))}
      </Section>
      <Section title={t("Vehicles")}>
        <Vehicles
          vehicles={data.vehicles}
          now={data.now}
          onPick={(id) => setOpen({ what: "vehicle", id })}
        />
      </Section>
      <Section title={t("Booked for later ({{number}})", { number: data.ahead.length })}>
        {list(data.ahead, t("Nothing booked for later."))}
      </Section>
      {open?.what === "new" && <CallDialog onClose={close} />}
      {open?.what === "correct" && <CallDialog trip={open.trip} onClose={close} />}
      {open?.what === "assign" && <AssignDialog trip={open.trip} onClose={close} />}
      {open?.what === "trip" && <TripDialog id={open.id} onClose={close} />}
      {vehicle && <VehicleDialog vehicle={vehicle} now={data.now} onClose={close} />}
    </>
  );
}

function Vehicles({
  vehicles,
  now,
  onPick,
}: {
  vehicles: BoardVehicle[];
  now: string;
  onPick: (id: string) => void;
}) {
  const t = useT();
  if (!vehicles.length)
    return (
      <p className="rounded-md border p-4 text-sm text-muted-foreground">
        {t("No vehicles yet. An administrator adds them in Settings.")}
      </p>
    );
  const states = vehicles.map((vehicle) => tileState(vehicle, now));
  return (
    <>
      <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {TILES.map((state) => {
          const { icon: Icon, text, dot } = TILE[state];
          return (
            <li key={state} className="flex items-center gap-1.5">
              <span aria-hidden className={cn("size-2.5 rounded-full", dot)} />
              <Icon aria-hidden className="size-4 text-muted-foreground" />
              <span className="font-semibold">
                {states.filter((s) => s === state).length}
              </span>{" "}
              {t(text)}
            </li>
          );
        })}
      </ul>
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(12rem,1fr))] gap-2">
        {vehicles.map((vehicle, index) => (
          <li key={vehicle.id}>
            <Tile
              vehicle={vehicle}
              state={states[index]}
              onPick={() => onPick(vehicle.id)}
            />
          </li>
        ))}
      </ul>
    </>
  );
}

function Tile({
  vehicle,
  state,
  onPick,
}: {
  vehicle: BoardVehicle;
  state: ReturnType<typeof tileState>;
  onPick: () => void;
}) {
  const t = useT();
  const { icon: Icon, text, tile } = TILE[state];
  const { expired, soon } = vehicle.papers;
  const notes = [
    vehicle.trip && t(STATUS[vehicle.trip.status]),
    vehicle.trip?.late && t("Should be back by now"),
    !vehicle.trip && state !== "available" && vehicle.state_reason,
    vehicle.next &&
      t("Next trip {{when}}", {
        when: `${formatDay(vehicle.next)}, ${formatTime(vehicle.next)}`,
      }),
    expired.length > 0 &&
      t("Out of date: {{list}}", {
        list: expired.map((paper) => t(PAPER[paper])).join(", "),
      }),
    soon.length > 0 &&
      t("Runs out soon: {{list}}", {
        list: soon.map((paper) => t(PAPER[paper])).join(", "),
      }),
    vehicle.missing.length > 0 &&
      t("Missing equipment: {{list}}", { list: vehicle.missing.join(", ") }),
  ].filter(Boolean);
  return (
    <button
      type="button"
      onClick={onPick}
      className={cn(
        "flex size-full min-h-24 cursor-pointer flex-col gap-1 rounded-lg border-2 border-b-4 p-2 text-left text-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
        tile,
        expired.length > 0 && "border-dashed border-red-600",
      )}
    >
      <span className="flex w-full items-center justify-between gap-1 font-semibold">
        {vehicle.registration}
        <Icon aria-hidden className="size-4 shrink-0" />
      </span>
      <span className="font-medium">{t(text)}</span>
      <span className="text-xs">{t(VEHICLE_KIND[vehicle.kind])}</span>
      {notes.map((note, index) => (
        <span key={index} className="text-xs">
          {note}
        </span>
      ))}
    </button>
  );
}
