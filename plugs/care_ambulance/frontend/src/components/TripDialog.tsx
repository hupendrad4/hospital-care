import { useState } from "react";
import { toast } from "sonner";

import { ErrorState, Labelled, Loading } from "@/components/Common";
import { ReasonDialog } from "@/components/ReasonDialog";
import { TripCard } from "@/components/TripCard";
import { VisitChoice } from "@/components/VisitChoice";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useAmbulance, useApi, useT, useWrite } from "@/lib/ambulance";
import { ambulancePath } from "@/lib/api";
import { formatDateTime, toDateTimeInput } from "@/lib/format";
import { BILL, EVENTS, isOut, money, toMoment } from "@/lib/trips";
import type { TripDetail } from "@/types";

const heading = "text-base leading-6 font-semibold";

/** Everything about one trip, and the steps that are not needed every time. */
export function TripDialog({ id, onClose }: { id: string; onClose: () => void }) {
  const t = useT();
  const { facilityId } = useAmbulance();
  const trip = useApi<TripDetail>(ambulancePath(facilityId, `trips/${id}/`));
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t("Trip details")}</DialogTitle>
        </DialogHeader>
        {trip.error ? (
          <ErrorState error={trip.error} retry={() => void trip.refetch()} />
        ) : !trip.data ? (
          <Loading />
        ) : (
          <Detail trip={trip.data} />
        )}
      </DialogContent>
    </Dialog>
  );
}

function useAct(trip: TripDetail) {
  const t = useT();
  return useWrite(
    ({ what, ...body }: { what: string } & Record<string, unknown>) => ({
      path: `trips/${trip.id}/${what}/`,
      body,
    }),
    () => toast.success(t("Saved")),
  );
}

function Detail({ trip }: { trip: TripDetail }) {
  const t = useT();
  const act = useAct(trip);
  const [end, setEnd] = useState("");
  const live = isOut(trip.status) || trip.status === "assigned";
  const out = isOut(trip.status);
  return (
    <>
      <ul>
        <TripCard trip={trip} />
      </ul>
      {trip.km !== null && (
        <p className="text-sm">
          {t("Distance: {{km}} km", { km: trip.km })} ({trip.odometer_start} –{" "}
          {trip.odometer_end})
        </p>
      )}
      {trip.expired_reason && (
        <p className="text-sm">
          {t("Vehicle used out of date: {{why}}", { why: trip.expired_reason })}
        </p>
      )}
      {trip.cancel_reason && (
        <p className="text-sm">
          {t("Cancelled: {{why}}", { why: trip.cancel_reason })}
        </p>
      )}
      {trip.status !== "cancelled" && <PatientLink key={trip.linked} trip={trip} />}
      {trip.status === "finished" && <Bill trip={trip} />}
      {live && trip.until && <BackBy key={trip.until} trip={trip} />}
      {trip.status !== "cancelled" && (
        <div className="flex flex-wrap gap-2">
          {["reached", "picked_up", "arrived"].includes(trip.status) && (
            <ReasonDialog
              action={t("Take back the last step")}
              size="sm"
              pending={act.isPending}
              onConfirm={(reason) => act.mutate({ what: "undo", reason })}
            />
          )}
          {trip.odometer_start !== null && trip.money.state !== "on_bill" && (
            <Reading trip={trip} />
          )}
          <ReasonDialog
            action={t("Cancel trip")}
            size="sm"
            destructive
            pending={act.isPending}
            onConfirm={(reason) =>
              act.mutate({
                what: "cancel",
                reason,
                odometer: out && end ? Number(end) : null,
              })
            }
          >
            {out && (
              <Labelled
                text={t("Odometer reading now, if known (km)")}
                hint={t("The vehicle becomes available at once.")}
              >
                {(field) => (
                  <Input
                    id={field}
                    type="number"
                    min={trip.odometer_start ?? 0}
                    value={end}
                    onChange={(event) => setEnd(event.target.value)}
                  />
                )}
              </Labelled>
            )}
            {trip.status === "finished" && (
              <p className="text-sm">
                {t("Use this only for a trip that should not count. If it is on the bill, the charge is taken off too.")}
              </p>
            )}
          </ReasonDialog>
        </div>
      )}
      <section>
        <h3 className={heading}>{t("What happened")}</h3>
        <ol className="mt-1 flex flex-col gap-1 text-sm">
          {trip.events.map((event, index) => (
            <li key={index}>
              <b>{EVENTS[event.what] ? t(EVENTS[event.what]) : event.what}</b>
              {event.note && `: ${event.note}`}
              <span className="block text-muted-foreground">
                {[formatDateTime(event.at), event.by].filter(Boolean).join(" · ")}
              </span>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}

function PatientLink({ trip }: { trip: TripDetail }) {
  const t = useT();
  const act = useAct(trip);
  const [visit, setVisit] = useState("");
  const [open, setOpen] = useState(false);
  const link = (body: object) => act.mutate({ what: "link", ...body });
  return (
    <section className="flex flex-col gap-2 text-sm">
      <h3 className={heading}>{t("Patient record")}</h3>
      <p>
        {trip.linked === "visit"
          ? t("Linked to a visit of {{name}}.", { name: trip.patient_name })
          : trip.linked === "patient"
            ? t("Linked to {{name}}, but not to a visit.", { name: trip.patient_name })
            : t("Not linked. Link a visit to put the trip on the patient's bill.")}
      </p>
      {trip.money.state === "on_bill" ? null : open ? (
        <>
          <VisitChoice value={visit} onChange={setVisit} />
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              disabled={!visit || act.isPending}
              onClick={() => link({ encounter: visit })}
            >
              {t("Link this visit")}
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={!visit || act.isPending}
              onClick={() => link({ encounter: visit, patient_only: true })}
            >
              {t("Link the patient only")}
            </Button>
          </div>
        </>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
            {trip.linked ? t("Link another") : t("Find the patient")}
          </Button>
          {trip.linked && (
            <Button
              size="sm"
              variant="outline"
              disabled={act.isPending}
              onClick={() => link({ encounter: null })}
            >
              {t("Remove link")}
            </Button>
          )}
        </div>
      )}
    </section>
  );
}

function Bill({ trip }: { trip: TripDetail }) {
  const t = useT();
  const { config } = useAmbulance();
  const act = useAct(trip);
  const { state, amount, note } = trip.money;
  return (
    <section className="flex flex-col gap-2 text-sm">
      <h3 className={heading}>{t("Charge")}</h3>
      {amount === null ? (
        <p>{t("No price is set for this kind of vehicle.")}</p>
      ) : (
        <p>
          <b className="text-lg">{money(amount)}</b> · {state && t(BILL[state])}
          <span className="block text-muted-foreground">
            {note}. {t("The amount includes any tax.")}
          </span>
        </p>
      )}
      {state === "to_collect" && amount !== null && (
        <p>{t("This add-on does not record payments.")}</p>
      )}
      {config.permissions.charge && state === "not_on_bill" && amount !== null && (
        <Button
          className="self-start"
          disabled={act.isPending}
          onClick={() => act.mutate({ what: "charge", amount })}
        >
          {t("Add {{amount}} to the patient's bill", { amount: money(amount) })}
        </Button>
      )}
      {config.permissions.charge && state === "on_bill" && (
        <div>
          <ReasonDialog
            action={t("Take off the bill")}
            size="sm"
            pending={act.isPending}
            onConfirm={(reason) => act.mutate({ what: "uncharge", reason })}
          />
        </div>
      )}
    </section>
  );
}

function BackBy({ trip }: { trip: TripDetail }) {
  const t = useT();
  const act = useAct(trip);
  const saved = toDateTimeInput(trip.until!);
  const [until, setUntil] = useState(saved);
  return (
    <div className="flex flex-wrap items-end gap-2">
      <div className="max-w-64 min-w-48 grow">
        <Labelled text={t("Expected back by")}>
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
      <Button
        variant="outline"
        disabled={!until || until === saved || act.isPending}
        onClick={() => act.mutate({ what: "until", until: toMoment(until) })}
      >
        {t("Save time")}
      </Button>
    </div>
  );
}

function Reading({ trip }: { trip: TripDetail }) {
  const t = useT();
  const act = useAct(trip);
  const [start, setStart] = useState(String(trip.odometer_start));
  const [end, setEnd] = useState(String(trip.odometer_end ?? ""));
  const ended = trip.odometer_end !== null;
  const box = (text: string, value: string, set: (value: string) => void) => (
    <Labelled text={text}>
      {(id) => (
        <Input
          id={id}
          type="number"
          min={0}
          value={value}
          onChange={(event) => set(event.target.value)}
        />
      )}
    </Labelled>
  );
  return (
    <ReasonDialog
      action={t("Correct the odometer")}
      size="sm"
      pending={act.isPending}
      onConfirm={(reason) =>
        act.mutate({
          what: "reading",
          reason,
          start: Number(start),
          end: ended ? Number(end) : null,
        })
      }
    >
      {box(t("At the start (km)"), start, setStart)}
      {ended && box(t("At the end (km)"), end, setEnd)}
    </ReasonDialog>
  );
}
