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
import { formatDay, formatTime } from "@/lib/format";
import { colorOf, span } from "@/lib/roster";
import { usePlaced, useT, useWrite } from "@/lib/shifts";
import { cn } from "@/lib/utils";
import type { Placed, Staff, StaffDuty, Week } from "@/types";

export interface Cell {
  person: Staff;
  day: string;
  duty?: StaffDuty;
}

/** Gives one person a shift on one or more days, or takes one away. */
export function DutyDialog({
  cell: { person, day, duty },
  week,
  days,
  ward,
  onClose,
}: {
  cell: Cell;
  week: Week;
  days: string[];
  ward: string;
  onClose: () => void;
}) {
  const t = useT();
  // Most people stay in one ward, so start with where they last worked.
  const usual = week.duties
    .filter((d) => d.user.id === person.id)
    .at(-1)?.location?.id;
  const [shift, setShift] = useState("");
  const [location, setLocation] = useState(ward || (usual ?? ""));
  const [chosen, setChosen] = useState([day]);
  const placed = usePlaced();
  const give = useWrite(
    (body: object) => ({ path: "duties/", body }),
    (result: Placed) => {
      placed(result);
      onClose();
    },
  );
  const remove = useWrite(
    (id: string) => ({ path: `duties/${id}/`, method: "DELETE" }),
    () => {
      toast.success(t("Shift removed"));
      onClose();
    },
  );
  const away = (date: string) =>
    week.leave.some(
      (l) =>
        l.user === person.id &&
        l.status === "approved" &&
        l.first <= date &&
        date <= l.last,
    );
  if (duty)
    return (
      <Dialog open onOpenChange={(open) => !open && onClose()}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{person.name}</DialogTitle>
            <DialogDescription>
              {formatDay(duty.day)} · {duty.name}, {formatTime(duty.start)} –{" "}
              {formatTime(duty.end)} · {duty.location?.name ?? t("No ward")}
            </DialogDescription>
          </DialogHeader>
          <p className="text-sm">
            {duty.published
              ? t("Staff can already see this shift. Tell the person if you remove it.")
              : t("This shift is not published yet.")}
          </p>
          <DialogFooter>
            <Button variant="outline" onClick={onClose}>
              {t("Go back")}
            </Button>
            <Button
              variant="destructive"
              disabled={remove.isPending}
              onClick={() => remove.mutate(duty.id)}
            >
              {t("Remove shift")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {t("Shift for {{name}}", { name: person.name })}
          </DialogTitle>
          <DialogDescription>{person.jobs.join(", ")}</DialogDescription>
        </DialogHeader>
        <div role="group" aria-label={t("Shift")} className="grid grid-cols-2 gap-2">
          {week.types.map((type) => (
            <button
              key={type.id}
              type="button"
              aria-pressed={shift === type.id}
              onClick={() => setShift(type.id)}
              className={cn(
                "cursor-pointer rounded-md border p-2 text-left text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring",
                colorOf(type.color),
                shift === type.id && "ring-2 ring-primary-600",
              )}
            >
              <b className="block">{type.name}</b>
              {span(type)}
            </button>
          ))}
        </div>
        <Labelled text={t("Ward")}>
          {(id) => (
            <Choice
              id={id}
              value={location}
              onChange={setLocation}
              none={t("No ward")}
              options={Object.fromEntries(week.places.map((p) => [p.id, p.name]))}
            />
          )}
        </Labelled>
        <fieldset>
          <legend className="mb-2 text-sm font-medium">{t("Days")}</legend>
          <div className="grid grid-cols-[repeat(auto-fill,minmax(9rem,1fr))] gap-2 text-sm">
            {days.map((date) => (
              <label key={date} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  className="size-4 accent-primary-700"
                  disabled={away(date)}
                  checked={chosen.includes(date)}
                  onChange={(event) =>
                    setChosen(
                      event.target.checked
                        ? [...chosen, date]
                        : chosen.filter((d) => d !== date),
                    )
                  }
                />
                {formatDay(date)}
                {away(date) && ` (${t("On leave")})`}
              </label>
            ))}
          </div>
        </fieldset>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={!shift || !chosen.length || give.isPending}
            onClick={() =>
              give.mutate({
                user: person.id,
                shift,
                location: location || null,
                days: chosen,
              })
            }
          >
            {t("Give shift")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
