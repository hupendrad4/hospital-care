import { useState } from "react";
import { toast } from "sonner";

import { Choice, Labelled } from "@/components/Common";
import { VisitChoice } from "@/components/VisitChoice";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useAmbulance, useT, useWrite } from "@/lib/ambulance";
import { toDateTimeInput } from "@/lib/format";
import { toMoment, TRIP_KIND, URGENCY } from "@/lib/trips";
import type { FullTrip, TripKind, Urgency } from "@/types";

/** Takes a new call, or corrects one. */
export function CallDialog({
  trip,
  onClose,
}: {
  trip?: FullTrip;
  onClose: () => void;
}) {
  const t = useT();
  const { config } = useAmbulance();
  const [draft, setDraft] = useState({
    kind: trip?.kind ?? ("to_hospital" as TripKind),
    urgency: trip?.urgency ?? ("" as Urgency | ""),
    caller_name: trip?.caller_name ?? "",
    caller_phone: trip?.caller_phone ?? "",
    patient_name: trip?.patient_name ?? "",
    pickup: trip?.pickup ?? "",
    drop: trip?.drop ?? "",
    reason: trip?.reason ?? "",
  });
  const [ahead, setAhead] = useState(trip?.ahead ?? false);
  const [wanted, setWanted] = useState(
    trip?.ahead ? toDateTimeInput(trip.wanted_at) : "",
  );
  const [linking, setLinking] = useState(false);
  const [visit, setVisit] = useState("");
  const save = useWrite(
    (body: object) => ({
      path: trip ? `trips/${trip.id}/` : "trips/",
      method: trip ? "PUT" : "POST",
      body,
    }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  const set = (change: Partial<typeof draft>) => setDraft({ ...draft, ...change });
  const toHere = draft.kind === "to_hospital";
  const field = (
    name: "caller_name" | "caller_phone" | "patient_name" | "pickup" | "drop",
    text: string,
    extra?: { hint?: string; type?: string; max?: number },
  ) => (
    <Labelled text={text} hint={extra?.hint}>
      {(id) => (
        <Input
          id={id}
          type={extra?.type ?? "text"}
          maxLength={extra?.max ?? 200}
          value={draft[name]}
          onChange={(event) => set({ [name]: event.target.value })}
        />
      )}
    </Labelled>
  );
  const ready =
    draft.urgency &&
    draft.caller_name.trim() &&
    draft.caller_phone.replaceAll(/\D/g, "").length >= 10 &&
    (toHere ? draft.pickup : draft.drop).trim() &&
    (!ahead || wanted);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{trip ? t("Correct the call") : t("New call")}</DialogTitle>
        </DialogHeader>
        <Labelled text={t("What is needed")}>
          {(id) => (
            <Choice
              id={id}
              value={draft.kind}
              onChange={(kind) =>
                kind && set({ kind: kind as TripKind, pickup: "", drop: "" })
              }
              options={Object.fromEntries(
                Object.entries(TRIP_KIND).map(([key, text]) => [key, t(text)]),
              )}
            />
          )}
        </Labelled>
        <Labelled text={t("How urgent")}>
          {(id) => (
            <Choice
              id={id}
              value={draft.urgency}
              onChange={(urgency) => set({ urgency: urgency as Urgency })}
              options={Object.fromEntries(
                Object.entries(URGENCY).map(([key, { text }]) => [key, t(text)]),
              )}
            />
          )}
        </Labelled>
        <div className="grid grid-cols-[repeat(auto-fit,minmax(11rem,1fr))] gap-3">
          {field("caller_name", t("Caller's name"))}
          {field("caller_phone", t("Caller's phone"), { type: "tel", max: 20 })}
        </div>
        {field("patient_name", t("Patient's name, if known"))}
        {field("pickup", t("Pick up from"), {
          max: 500,
          hint: toHere
            ? t("Address and a landmark")
            : t("Leave empty for {{name}}", { name: config.facility }),
        })}
        {field("drop", t("Take to"), {
          max: 500,
          hint: toHere
            ? t("Leave empty for {{name}}", { name: config.facility })
            : t("Address and a landmark"),
        })}
        <Labelled text={t("What happened, or why (optional)")}>
          {(id) => (
            <Textarea
              id={id}
              maxLength={500}
              value={draft.reason}
              onChange={(event) => set({ reason: event.target.value })}
            />
          )}
        </Labelled>
        {(!trip || trip.status === "requested") && (
          <fieldset className="flex flex-col gap-2 text-sm">
            <legend className="mb-2 font-medium">{t("When")}</legend>
            <label className="flex items-center gap-2">
              <input
                type="radio"
                name="ambulance-when"
                checked={!ahead}
                onChange={() => setAhead(false)}
              />
              {t("Now")}
            </label>
            <label className="flex items-center gap-2">
              <input
                type="radio"
                name="ambulance-when"
                checked={ahead}
                onChange={() => setAhead(true)}
              />
              {t("Book for later")}
            </label>
            {ahead && (
              <Input
                type="datetime-local"
                className="max-w-64"
                aria-label={t("Wanted at")}
                value={wanted}
                onChange={(event) => setWanted(event.target.value)}
              />
            )}
          </fieldset>
        )}
        {!trip &&
          (linking ? (
            <VisitChoice value={visit} onChange={setVisit} />
          ) : (
            <Button
              variant="outline"
              size="sm"
              className="self-start"
              onClick={() => setLinking(true)}
            >
              {t("Link to a visit (optional)")}
            </Button>
          ))}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={!ready || save.isPending}
            onClick={() =>
              save.mutate({
                ...draft,
                wanted_at: ahead ? toMoment(wanted) : null,
                ...(!trip && visit ? { encounter: visit } : {}),
              })
            }
          >
            {trip ? t("Save") : t("Save call")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
