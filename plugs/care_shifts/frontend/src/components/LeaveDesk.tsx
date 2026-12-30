import { useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, Section } from "@/components/Common";
import { LeaveForm, LeaveLine } from "@/components/LeaveForm";
import { ReasonDialog } from "@/components/ReasonDialog";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { shiftsPath } from "@/lib/api";
import { formatDay } from "@/lib/format";
import { useApi, useShifts, useT, useWrite } from "@/lib/shifts";
import type { Leave, Staff, Waiting } from "@/types";

interface Decision {
  id: string;
  approve: boolean;
  note?: string;
  remove_duties?: number;
}

export function LeaveDesk() {
  const t = useT();
  const { facilityId } = useShifts();
  const [entering, setEntering] = useState(false);
  const [approving, setApproving] = useState<Waiting | null>(null);
  const list = useApi<{ waiting: Waiting[]; approved: Leave[]; staff: Staff[] }>(
    shiftsPath(facilityId, "leave/"),
  );
  const decide = useWrite(
    ({ id, ...body }: Decision) => ({ path: `leave/${id}/decide/`, body }),
    () => {
      toast.success(t("Answer saved"));
      setApproving(null);
    },
  );
  const cancel = useWrite(
    (id: string) => ({ path: `leave/${id}/cancel/` }),
    () => toast.success(t("Leave cancelled")),
  );
  if (list.error)
    return <ErrorState error={list.error} retry={() => void list.refetch()} />;
  if (!list.data) return <Loading />;
  const { waiting, approved, staff } = list.data;
  return (
    <div className="grid items-start gap-6 @4xl:grid-cols-2">
      <Section
        title={t("Waiting for an answer")}
        actions={
          <Button size="sm" variant="outline" onClick={() => setEntering(true)}>
            {t("Enter leave for someone")}
          </Button>
        }
      >
        {!waiting.length && (
          <p className="rounded-lg border p-6 text-center text-sm text-muted-foreground">
            {t("No requests are waiting.")}
          </p>
        )}
        <ul className="flex flex-col gap-2">
          {waiting.map((leave) => (
            <LeaveLine key={leave.id} leave={leave} showName>
              {leave.own ? (
                <span className="text-muted-foreground">
                  {t("Someone else must decide this")}
                </span>
              ) : (
                <div className="flex gap-2">
                  <ReasonDialog
                    action={t("Refuse")}
                    size="sm"
                    pending={decide.isPending}
                    onConfirm={(note) =>
                      decide.mutate({ id: leave.id, approve: false, note })
                    }
                  />
                  <Button size="sm" onClick={() => setApproving(leave)}>
                    {t("Approve")}
                  </Button>
                </div>
              )}
              <Effects leave={leave} />
            </LeaveLine>
          ))}
        </ul>
      </Section>
      <Section title={t("Approved, now or later")}>
        {!approved.length && (
          <p className="rounded-lg border p-6 text-center text-sm text-muted-foreground">
            {t("Nobody has approved leave.")}
          </p>
        )}
        <ul className="flex flex-col gap-2">
          {approved.map((leave) => (
            <LeaveLine key={leave.id} leave={leave} showName>
              <Button
                variant="outline"
                size="sm"
                disabled={cancel.isPending}
                onClick={() => cancel.mutate(leave.id)}
              >
                {t("Cancel leave")}
              </Button>
            </LeaveLine>
          ))}
        </ul>
      </Section>
      {entering && <LeaveForm staff={staff} onClose={() => setEntering(false)} />}
      {approving && (
        <Dialog open onOpenChange={(open) => !open && setApproving(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>
                {t("Approve leave for {{name}}?", { name: approving.user.name })}
              </DialogTitle>
              <DialogDescription>
                {formatDay(approving.first)} – {formatDay(approving.last)}
              </DialogDescription>
            </DialogHeader>
            <Effects leave={approving} />
            <DialogFooter>
              <Button variant="outline" onClick={() => setApproving(null)}>
                {t("Go back")}
              </Button>
              <Button
                disabled={decide.isPending}
                onClick={() =>
                  decide.mutate({
                    id: approving.id,
                    approve: true,
                    remove_duties: approving.duties.length,
                  })
                }
              >
                {approving.duties.length
                  ? t("Approve and remove shifts")
                  : t("Approve")}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
}

/** What approving would disturb. */
function Effects({ leave }: { leave: Waiting }) {
  const t = useT();
  if (!leave.duties.length && !leave.appointments) return null;
  return (
    <div className="basis-full rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
      {leave.duties.length > 0 && (
        <p>
          {t("Already on the roster, and removed if you approve:")}{" "}
          {leave.duties
            .map((duty) => `${formatDay(duty.day)} ${duty.name}`)
            .join(", ")}
        </p>
      )}
      {leave.appointments > 0 && (
        <p>
          {t("Patient appointments on these days: {{number}}. They stay booked, so move them on the Appointments page.", {
            number: leave.appointments,
          })}
        </p>
      )}
    </div>
  );
}
