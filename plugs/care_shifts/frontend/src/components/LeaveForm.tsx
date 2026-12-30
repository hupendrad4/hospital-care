import { useState, type ReactNode } from "react";
import { toast } from "sonner";

import { Choice, Labelled } from "@/components/Common";
import { Badge } from "@/components/ui/badge";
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
import { formatDay } from "@/lib/format";
import { KINDS } from "@/lib/roster";
import { useShifts, useT, useWrite } from "@/lib/shifts";
import type { Leave, LeaveStatus, Staff } from "@/types";

/** Asks for leave, or enters it for someone else when a staff list is given. */
export function LeaveForm({
  staff,
  onClose,
}: {
  staff?: Staff[];
  onClose: () => void;
}) {
  const t = useT();
  const { today } = useShifts().config;
  const [user, setUser] = useState("");
  const [first, setFirst] = useState(today);
  const [last, setLast] = useState(today);
  const [kind, setKind] = useState("casual");
  const [reason, setReason] = useState("");
  const send = useWrite(
    (body: object) => ({ path: "leave/", body }),
    () => {
      toast.success(t("Leave request sent"));
      onClose();
    },
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {staff ? t("Enter leave for someone") : t("Ask for leave")}
          </DialogTitle>
          <DialogDescription>
            {t("Only the people who decide leave can see the type and reason.")}
          </DialogDescription>
        </DialogHeader>
        {staff && (
          <Labelled text={t("Person")}>
            {(id) => (
              <Choice
                id={id}
                value={user}
                onChange={setUser}
                options={Object.fromEntries(
                  staff.map((p) => [p.id, `${p.name} (${p.jobs.join(", ")})`]),
                )}
              />
            )}
          </Labelled>
        )}
        <div className="grid grid-cols-2 gap-3">
          <Labelled text={t("First day")}>
            {(id) => (
              <Input
                id={id}
                type="date"
                value={first}
                onChange={(event) => {
                  setFirst(event.target.value);
                  if (event.target.value > last) setLast(event.target.value);
                }}
              />
            )}
          </Labelled>
          <Labelled text={t("Last day")}>
            {(id) => (
              <Input
                id={id}
                type="date"
                min={first}
                value={last}
                onChange={(event) => setLast(event.target.value)}
              />
            )}
          </Labelled>
        </div>
        <Labelled text={t("Type of leave")}>
          {(id) => (
            <Choice
              id={id}
              value={kind}
              onChange={setKind}
              options={Object.fromEntries(
                Object.entries(KINDS).map(([key, name]) => [key, t(name)]),
              )}
            />
          )}
        </Labelled>
        <Labelled text={t("Reason (optional)")}>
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
            disabled={
              !first || !last || last < first || (staff && !user) || send.isPending
            }
            onClick={() =>
              send.mutate({ first, last, kind, reason, ...(staff && { user }) })
            }
          >
            {t("Send request")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

const TONE = {
  requested: "yellow",
  approved: "green",
  refused: "danger",
  cancelled: "secondary",
} as const;

export function LeaveLine({
  leave,
  showName,
  children,
}: {
  leave: Leave;
  showName?: boolean;
  children?: ReactNode;
}) {
  const t = useT();
  const names: Record<LeaveStatus, string> = {
    requested: t("Waiting"),
    approved: t("Approved"),
    refused: t("Refused"),
    cancelled: t("Cancelled"),
  };
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-card p-3 text-sm">
      <div className="min-w-0">
        {showName && <b className="block font-semibold">{leave.user.name}</b>}
        <span className="font-medium">
          {formatDay(leave.first)}
          {leave.last !== leave.first && ` – ${formatDay(leave.last)}`}
        </span>{" "}
        <Badge variant={TONE[leave.status]}>{names[leave.status]}</Badge>
        <span className="block text-muted-foreground">
          {t(KINDS[leave.kind] ?? leave.kind)}
          {leave.reason && ` · ${leave.reason}`}
        </span>
        {leave.decision_note && (
          <span className="block">
            {leave.decided_by}: {leave.decision_note}
          </span>
        )}
      </div>
      {children}
    </li>
  );
}
