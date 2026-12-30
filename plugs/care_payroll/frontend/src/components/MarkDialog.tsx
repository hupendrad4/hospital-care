import { useState } from "react";
import { toast } from "sonner";

import { Choice, Labelled, Tick } from "@/components/Common";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { formatDateTime, formatDay } from "@/lib/format";
import { closeWhenStale } from "@/lib/api";
import { STATES } from "@/lib/pay";
import { useT, useWrite } from "@/lib/payroll";
import type { Change, Duty, Outcome } from "@/types";

/** Marks one shift, or several that nobody has marked yet, the same way. */
export function MarkDialog({
  duties,
  onClose,
}: {
  duties: Duty[];
  onClose: () => void;
}) {
  const t = useT();
  const one = duties.length === 1 ? duties[0] : null;
  const marked = !!one && one.version > 0;
  const [outcome, setOutcome] = useState<Outcome | "">(
    marked ? (one.state as Outcome) : one ? "" : "worked",
  );
  const [late, setLate] = useState(one?.late ?? false);
  const [early, setEarly] = useState(one?.left_early ?? false);
  const [reason, setReason] = useState("");
  const send = useWrite(
    (body: object) => ({ path: "attendance/mark/", body }),
    () => {
      toast.success(t("Attendance saved"));
      onClose();
    },
  );
  const steps: Record<Change["step"], string> = {
    arrived: t("Pressed I have arrived"),
    left: t("Pressed I am leaving"),
    marked: t("Marked by a manager"),
  };
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {one
              ? `${one.user.name}, ${formatDay(one.start)}, ${one.shift}`
              : t("Mark {{number}} shifts the same way", { number: duties.length })}
          </DialogTitle>
          <DialogDescription>
            {t("Your name and reason are kept, and the person can see them. A month whose pay is already final does not change.")}
          </DialogDescription>
        </DialogHeader>
        <Labelled text={t("What happened?")}>
          {(id) => (
            <Choice
              id={id}
              value={outcome}
              onChange={(value) => setOutcome(value as Outcome)}
              options={Object.fromEntries(
                (["worked", "half", "absent"] as const).map((key) => [
                  key,
                  t(STATES[key].name),
                ]),
              )}
            />
          )}
        </Labelled>
        {outcome && outcome !== "absent" && (
          <div className="flex flex-wrap gap-4">
            <Tick text={t("Came late")} checked={late} onChange={setLate} />
            <Tick text={t("Left early")} checked={early} onChange={setEarly} />
          </div>
        )}
        <Labelled
          text={t("Reason")}
          hint={t("Such as: checked with the ward register")}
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
        {one && one.changes.length > 0 && (
          <div className="text-sm">
            <h3 className="text-sm leading-5 font-semibold">{t("Before")}</h3>
            <ul className="flex max-h-40 flex-col gap-1 overflow-y-auto text-muted-foreground">
              {one.changes.map((change) => (
                <li key={change.at + change.step}>
                  {formatDateTime(change.at)}, {change.by}: {steps[change.step]}
                  {" · "}
                  {[
                    t(STATES[change.outcome].name),
                    change.late && t("Late"),
                    change.left_early && t("Left early"),
                    change.reason,
                  ]
                    .filter(Boolean)
                    .join(", ")}
                </li>
              ))}
            </ul>
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={!outcome || !reason.trim() || send.isPending}
            onClick={() =>
              send.mutate(
                {
                  duties: duties.map(({ id, version }) => ({ id, version })),
                  outcome,
                  late: outcome !== "absent" && late,
                  left_early: outcome !== "absent" && early,
                  reason: reason.trim(),
                },
                closeWhenStale(onClose),
              )
            }
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
