import { TriangleAlert } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Choice, ErrorState, Labelled, Loading } from "@/components/Common";
import { PaperNotes } from "@/components/PaperNotes";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useAmbulance, useApi, useT, useWrite } from "@/lib/ambulance";
import { ambulancePath } from "@/lib/api";
import { toDateTimeInput } from "@/lib/format";
import {
  addHours,
  PAPER,
  toMoment,
  TRIP_KIND,
  VEHICLE_KIND,
} from "@/lib/trips";
import { cn } from "@/lib/utils";
import type { Choices, FullTrip } from "@/types";

/** Chooses the vehicle and crew, or changes them before the vehicle leaves. */
export function AssignDialog({
  trip,
  onClose,
}: {
  trip: FullTrip;
  onClose: () => void;
}) {
  const t = useT();
  const { facilityId } = useAmbulance();
  const changing = trip.status === "assigned";
  // A trip for now starts when the button is pressed.
  const [start, setStart] = useState(
    trip.ahead ? toDateTimeInput(trip.start ?? trip.wanted_at) : "",
  );
  const [until, setUntil] = useState(() =>
    toDateTimeInput(trip.until ?? addHours(start || new Date(), 2)),
  );
  const [vehicle, setVehicle] = useState(trip.vehicle?.id ?? "");
  const [driver, setDriver] = useState(trip.driver?.id ?? "");
  const [helper, setHelper] = useState(trip.helper?.id ?? "");
  const [reason, setReason] = useState(trip.expired_reason);
  const ordered = Boolean(until) && (!trip.ahead || (Boolean(start) && start < until));
  const times: Record<string, string> = ordered
    ? { until: toMoment(until), ...(start ? { start: toMoment(start) } : {}) }
    : {};
  const choices = useApi<Choices>(
    ambulancePath(
      facilityId,
      `trips/${trip.id}/choices/?${new URLSearchParams(times)}`,
    ),
    { enabled: ordered },
  );
  const assign = useWrite(
    (body: object) => ({ path: `trips/${trip.id}/assign/`, body }),
    () => {
      toast.success(t("Vehicle assigned"));
      onClose();
    },
  );
  const crew = choices.data?.crew ?? [];
  const free = crew.filter((person) => !person.busy);
  const names = (people: typeof crew) =>
    Object.fromEntries(people.map((person) => [person.id, person.name]));
  // Someone who became busy is dropped from the list, and so must be chosen again.
  const drivers = names(
    free.filter((person) => person.may_drive && !person.licence_expired),
  );
  const helpers = names(free.filter((person) => person.id !== driver));
  const chosen = choices.data?.vehicles.find((item) => item.id === vehicle);
  const expired = chosen?.papers.expired ?? [];
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {changing ? t("Change vehicle or crew") : t("Assign a vehicle")}
          </DialogTitle>
          <DialogDescription>
            {t(TRIP_KIND[trip.kind])}: {trip.pickup} → {trip.drop}
          </DialogDescription>
        </DialogHeader>
        <div className="grid grid-cols-[repeat(auto-fit,minmax(12rem,1fr))] gap-3">
          {trip.ahead && (
            <Labelled text={t("Vehicle leaves at")}>
              {(id) => (
                <Input
                  id={id}
                  type="datetime-local"
                  value={start}
                  onChange={(event) => setStart(event.target.value)}
                />
              )}
            </Labelled>
          )}
          <Labelled
            text={t("Expected back by")}
            hint={t("A guess is fine. You can change it during the trip.")}
          >
            {(id) => (
              <Input
                id={id}
                type="datetime-local"
                value={until}
                onChange={(event) => setUntil(event.target.value)}
              />
            )}
          </Labelled>
        </div>
        {choices.error ? (
          <ErrorState error={choices.error} retry={() => void choices.refetch()} />
        ) : !ordered ? (
          <p className="text-sm">{t("Enter the times first.")}</p>
        ) : !choices.data ? (
          <Loading />
        ) : (
          <>
            <fieldset>
              <legend className="mb-2 text-sm font-medium">{t("Vehicle")}</legend>
              {!choices.data.vehicles.length && (
                <p className="text-sm text-muted-foreground">
                  {t("No vehicles yet. An administrator adds them in Settings.")}
                </p>
              )}
              <div className="flex flex-col gap-2">
                {choices.data.vehicles.map((item) => {
                  const blocked = Boolean(item.busy) || !item.usable;
                  return (
                    <label
                      key={item.id}
                      className={cn(
                        "flex items-start gap-3 rounded-md border p-3 text-sm has-checked:border-primary-600 has-checked:bg-muted",
                        blocked
                          ? "text-muted-foreground"
                          : "cursor-pointer hover:bg-muted-background",
                      )}
                    >
                      <input
                        type="radio"
                        name="ambulance-vehicle"
                        className="mt-1"
                        disabled={blocked}
                        checked={vehicle === item.id}
                        onChange={() => setVehicle(item.id)}
                      />
                      <span className="flex flex-col gap-1">
                        <span>
                          <b>{item.registration}</b> · {t(VEHICLE_KIND[item.kind])}
                        </span>
                        {item.busy ? (
                          <span>{t("Not free: {{why}}", { why: item.busy })}</span>
                        ) : !item.usable ? (
                          <span>
                            {t("Not in use: {{why}}", { why: item.state_reason })}
                          </span>
                        ) : (
                          <PaperNotes papers={item.papers} />
                        )}
                        {item.missing.length > 0 && (
                          <span>
                            {t("Missing equipment: {{list}}", {
                              list: item.missing.join(", "),
                            })}
                          </span>
                        )}
                      </span>
                    </label>
                  );
                })}
              </div>
            </fieldset>
            {expired.length > 0 && (
              <>
                <Alert
                  variant="destructive"
                  className="border-2 border-red-600 bg-red-100 dark:bg-red-950"
                >
                  <TriangleAlert />
                  <AlertTitle>
                    {t("Out of date: {{list}}", {
                      list: expired.map((paper) => t(PAPER[paper])).join(", "),
                    })}
                  </AlertTitle>
                  <AlertDescription>
                    {t("Choose another vehicle if you can. Your reason is saved with your name.")}
                  </AlertDescription>
                </Alert>
                <Labelled text={t("Why it is used anyway")}>
                  {(id) => (
                    <Textarea
                      id={id}
                      maxLength={500}
                      value={reason}
                      onChange={(event) => setReason(event.target.value)}
                    />
                  )}
                </Labelled>
              </>
            )}
            <div className="grid grid-cols-[repeat(auto-fit,minmax(12rem,1fr))] gap-3">
              <Labelled text={t("Driver")}>
                {(id) => (
                  <Choice
                    id={id}
                    value={drivers[driver] ? driver : ""}
                    onChange={setDriver}
                    options={drivers}
                  />
                )}
              </Labelled>
              <Labelled text={t("Helper (optional)")}>
                {(id) => (
                  <Choice
                    id={id}
                    value={helpers[helper] ? helper : ""}
                    onChange={setHelper}
                    none={t("No helper")}
                    options={helpers}
                  />
                )}
              </Labelled>
            </div>
            {crew.some((person) => person.busy || person.licence_expired) && (
              <ul className="text-sm text-muted-foreground">
                {crew
                  .filter((person) => person.busy || person.licence_expired)
                  .map((person) => (
                    <li key={person.id}>
                      {person.name}:{" "}
                      {person.busy ?? t("driving licence has run out, cannot drive")}
                    </li>
                  ))}
              </ul>
            )}
          </>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={
              !chosen ||
              Boolean(chosen.busy) ||
              !chosen.usable ||
              !drivers[driver] ||
              (expired.length > 0 && !reason.trim()) ||
              assign.isPending
            }
            onClick={() =>
              assign.mutate({
                ...times,
                vehicle,
                driver,
                helper: helpers[helper] ? helper : null,
                expired_reason: expired.length ? reason.trim() : "",
                change: changing,
              })
            }
          >
            {changing ? t("Save") : t("Assign")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
