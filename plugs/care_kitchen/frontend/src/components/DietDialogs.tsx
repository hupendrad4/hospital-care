import { useState } from "react";
import { toast } from "sonner";

import { Choice, Labelled } from "@/components/Common";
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
import { shiftDay, toDateTimeInput } from "@/lib/format";
import { useKitchen, useT, useWrite } from "@/lib/kitchen";
import { CHOICES, clock, rupees } from "@/lib/meals";
import type { Choice as Food, Hold, Visit } from "@/types";

interface Props {
  encounterId: string;
  visit: Visit;
  onClose: () => void;
}

/** Local time from a date and time field, as an exact moment. Empty means now. */
const moment = (value: string) => (value ? new Date(value).toISOString() : null);

/** Changes always reach the kitchen, but someone may already be cooking. */
export function useLateWarning() {
  const t = useT();
  return ({ past_cutoff }: { past_cutoff: string[] }) => {
    toast.success(t("Saved"));
    if (past_cutoff.length)
      toast.warning(
        t("The kitchen has already started on {{meals}}. Phone the kitchen about this change.", {
          meals: past_cutoff.join(", "),
        }),
        { duration: 15_000 },
      );
  };
}

function useSend(path: string, onClose: () => void) {
  const warn = useLateWarning();
  return useWrite(
    (body: object) => ({ path, body }),
    (result: { past_cutoff: string[] }) => {
      warn(result);
      onClose();
    },
  );
}

const foods = (t: (text: string) => string) =>
  Object.fromEntries(Object.entries(CHOICES).map(([key, text]) => [key, t(text)]));

export function OrderDialog({ encounterId, visit, onClose }: Props) {
  const t = useT();
  const old = visit.current;
  const [draft, setDraft] = useState({
    // A diet the hospital no longer uses must be chosen again.
    diet: visit.diets.some((d) => d.id === old?.diet_id) ? old!.diet_id : "",
    choice: (old?.choice ?? "") as Food | "",
    avoid: old?.avoid ?? "",
    instructions: old?.instructions ?? "",
    start: "",
    // As it was when this opened, like the texts above.
    seen: visit.last_order,
  });
  const set = (change: Partial<typeof draft>) => setDraft({ ...draft, ...change });
  const send = useSend(`visits/${encounterId}/order/`, onClose);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{old ? t("Change diet") : t("Set diet")}</DialogTitle>
          <DialogDescription>
            {old || visit.planned.length
              ? t("This replaces the present diet, and any planned one, from its start. Old orders stay in the history.")
              : t("It stays until you change it or the patient leaves.")}
          </DialogDescription>
        </DialogHeader>
        {!!visit.allergies?.length && (
          <p className="text-sm font-semibold text-red-800">
            {t("Food allergy: {{list}}", {
              list: visit.allergies.map((a) => a.name).join(", "),
            })}{" "}
            <span className="font-normal">{t("The kitchen already sees this.")}</span>
          </p>
        )}
        <div className="grid grid-cols-2 gap-3">
          <Labelled
            text={t("Diet")}
            hint={visit.diets.length ? undefined : t("The hospital has not set up any diets yet.")}
          >
            {(id) => (
              <Choice
                id={id}
                value={draft.diet}
                onChange={(diet) => set({ diet })}
                options={Object.fromEntries(visit.diets.map((d) => [d.id, d.name]))}
              />
            )}
          </Labelled>
          <Labelled text={t("Food choice")}>
            {(id) => (
              <Choice
                id={id}
                value={draft.choice}
                onChange={(choice) => set({ choice: choice as Food })}
                options={foods(t)}
              />
            )}
          </Labelled>
        </div>
        <Labelled text={t("Food allergies and foods to avoid")} hint={t("The kitchen sees this.")}>
          {(id) => (
            <Input
              id={id}
              maxLength={300}
              value={draft.avoid}
              onChange={(event) => set({ avoid: event.target.value })}
            />
          )}
        </Labelled>
        <Labelled
          text={t("Instructions for the kitchen")}
          hint={t("The kitchen sees this. Do not write the illness or treatment here.")}
        >
          {(id) => (
            <Textarea
              id={id}
              maxLength={500}
              value={draft.instructions}
              onChange={(event) => set({ instructions: event.target.value })}
            />
          )}
        </Labelled>
        <Labelled text={t("Starts")} hint={t("Leave empty to start now.")}>
          {(id) => (
            <Input
              id={id}
              type="datetime-local"
              min={toDateTimeInput(visit.now)}
              value={draft.start}
              onChange={(event) => set({ start: event.target.value })}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={!draft.diet || !draft.choice || send.isPending}
            onClick={() => send.mutate({ ...draft, start: moment(draft.start) })}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function HoldDialog({
  encounterId,
  visit,
  hold,
  onClose,
}: Props & { hold?: Hold }) {
  const t = useT();
  const planned = hold && new Date(hold.start) > new Date(visit.now);
  const [start, setStart] = useState(planned ? toDateTimeInput(hold.start) : "");
  const [end, setEnd] = useState(hold?.end ? toDateTimeInput(hold.end) : "");
  const [reason, setReason] = useState(hold?.reason ?? "");
  const send = useSend(`visits/${encounterId}/hold/`, onClose);
  const wrong = Boolean(end && new Date(end) <= new Date(start || visit.now));
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t("Nothing by mouth")}</DialogTitle>
          <DialogDescription>
            {t("The kitchen sends no food in this time. The diet starts again when it ends.")}
            {hold && ` ${t("These times replace the present ones.")}`}
          </DialogDescription>
        </DialogHeader>
        <div className="grid grid-cols-2 gap-3">
          <Labelled text={t("Starts")} hint={t("Leave empty to start now.")}>
            {(id) => (
              <Input
                id={id}
                type="datetime-local"
                min={toDateTimeInput(visit.now)}
                value={start}
                onChange={(event) => setStart(event.target.value)}
              />
            )}
          </Labelled>
          <Labelled
            text={t("Ends")}
            hint={
              wrong
                ? t("The end must be after the start.")
                : t("Leave empty if not known. Then someone must end it here.")
            }
          >
            {(id) => (
              <Input
                id={id}
                type="datetime-local"
                aria-invalid={wrong}
                min={start || toDateTimeInput(visit.now)}
                value={end}
                onChange={(event) => setEnd(event.target.value)}
              />
            )}
          </Labelled>
        </div>
        <Labelled
          text={t("Reason (optional)")}
          hint={t("Only doctors and nurses see this. The kitchen does not.")}
        >
          {(id) => (
            <Textarea
              id={id}
              maxLength={500}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={wrong || send.isPending}
            onClick={() =>
              send.mutate({
                start: moment(start),
                end: moment(end),
                reason,
                replaces: hold?.id ?? null,
              })
            }
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function ExtraDialog({ encounterId, visit, onClose }: Props) {
  const t = useT();
  const { today } = useKitchen().config;
  const [draft, setDraft] = useState({
    day: today,
    meal: "",
    choice: "" as Food | "",
    quantity: 1,
    note: "",
  });
  const set = (change: Partial<typeof draft>) => setDraft({ ...draft, ...change });
  const send = useWrite(
    (body: object) => ({ path: `visits/${encounterId}/extra/`, body }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  const meal = visit.meals.find((item) => item.id === draft.meal);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t("Order a visitor meal")}</DialogTitle>
          <DialogDescription>
            {t("For someone staying with the patient. It is not the patient's own meal.")}
          </DialogDescription>
        </DialogHeader>
        <div className="grid grid-cols-2 gap-3">
          <Labelled text={t("Day")}>
            {(id) => (
              <Input
                id={id}
                type="date"
                min={today}
                max={shiftDay(today, 7)}
                value={draft.day}
                onChange={(event) => set({ day: event.target.value })}
              />
            )}
          </Labelled>
          <Labelled text={t("Meal")}>
            {(id) => (
              <Choice
                id={id}
                value={draft.meal}
                onChange={(next) => set({ meal: next })}
                options={Object.fromEntries(
                  visit.meals.map((m) => [m.id, `${m.name}, ${clock(m.serve_time)}`]),
                )}
              />
            )}
          </Labelled>
          <Labelled text={t("Food choice")}>
            {(id) => (
              <Choice
                id={id}
                value={draft.choice}
                onChange={(choice) => set({ choice: choice as Food })}
                options={foods(t)}
              />
            )}
          </Labelled>
          <Labelled text={t("How many")}>
            {(id) => (
              <Input
                id={id}
                type="number"
                min={1}
                max={10}
                value={draft.quantity || ""}
                onChange={(event) => set({ quantity: Number(event.target.value) })}
              />
            )}
          </Labelled>
        </div>
        <Labelled text={t("Note for the kitchen")}>
          {(id) => (
            <Input
              id={id}
              maxLength={200}
              value={draft.note}
              onChange={(event) => set({ note: event.target.value })}
            />
          )}
        </Labelled>
        {meal && (
          <p className="text-sm">
            {meal.price
              ? t("{{price}} for each meal, plus any tax, is added to the patient's bill when it is delivered.", {
                  price: rupees(meal.price),
                })
              : t("The hospital does not charge for this meal.")}
          </p>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={
              !draft.day ||
              !draft.meal ||
              !draft.choice ||
              !(draft.quantity >= 1 && draft.quantity <= 10) ||
              send.isPending
            }
            onClick={() => send.mutate(draft)}
          >
            {t("Order")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
