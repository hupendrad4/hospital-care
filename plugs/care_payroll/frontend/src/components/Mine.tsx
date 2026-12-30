import { useState } from "react";
import { toast } from "sonner";

import {
  ErrorState,
  Loading,
  MonthPicker,
  Quiet,
  Section,
} from "@/components/Common";
import { DutyLine } from "@/components/DutyLine";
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
import { payrollPath } from "@/lib/api";
import { formatDate, formatTime } from "@/lib/format";
import { KINDS, money, monthName } from "@/lib/pay";
import { useApi, usePayroll, useT, useWrite } from "@/lib/payroll";
import type { Duty, LeaveLeft, Mine as MineData, Slip } from "@/types";

export function Mine({ onOpen }: { onOpen: (slip: Slip) => void }) {
  const t = useT();
  const { facilityId, config } = usePayroll();
  const [month, setMonth] = useState(config.today.slice(0, 7));
  const [leaving, setLeaving] = useState<Duty | null>(null);
  const mine = useApi<MineData>(
    payrollPath(facilityId, `mine/?month=${month}`),
    // The buttons appear and go with the time.
    { refetchInterval: 60_000 },
  );
  const slips = useApi<{ slips: Slip[] }>(payrollPath(facilityId, "payslips/"));
  const press = useWrite(
    ({ id, step }: { id: string; step: "arrive" | "leave" }) => ({
      path: `attendance/${id}/${step}/`,
    }),
    () => {
      toast.success(t("Saved"));
      setLeaving(null);
    },
  );
  if (mine.error)
    return <ErrorState error={mine.error} retry={() => void mine.refetch()} />;
  // Another month is loading: keep the picker on screen.
  const now = new Date(mine.dataUpdatedAt || 0).toISOString();
  return (
    <div className="grid items-start gap-6 @4xl:grid-cols-2">
      <Section title={t("My shift now")}>
        {!mine.data ? (
          <Loading />
        ) : mine.data.now.length ? (
          <ul className="flex flex-col gap-2">
            {mine.data.now.map((duty) => (
              <DutyLine key={duty.id} duty={duty} now={now} showDay>
                {duty.can_arrive && (
                  <Button
                    disabled={press.isPending}
                    onClick={() => press.mutate({ id: duty.id, step: "arrive" })}
                  >
                    {t("I have arrived")}
                  </Button>
                )}
                {duty.can_leave && (
                  <Button variant="outline" onClick={() => setLeaving(duty)}>
                    {t("I am leaving")}
                  </Button>
                )}
              </DutyLine>
            ))}
          </ul>
        ) : (
          <Quiet>{t("You have no shift now or in the next hours.")}</Quiet>
        )}
        <p className="text-sm text-muted-foreground">
          {t("You can press I have arrived from {{early}} minutes before the shift. More than {{grace}} minutes after the start is late.", {
            early: config.early_minutes,
            grace: config.grace_minutes,
          })}
        </p>
      </Section>
      <Section title={t("My payslips")}>
        {slips.error ? (
          <ErrorState
            error={slips.error}
            retry={() => void slips.refetch()}
          />
        ) : !slips.data ? (
          <Loading />
        ) : slips.data.slips.length ? (
          <ul className="flex flex-col gap-2">
            {slips.data.slips.map((slip) => (
              <li
                key={slip.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-card p-3 text-sm"
              >
                <span>
                  <b className="block font-semibold">{monthName(slip.month!)}</b>
                  {money(slip.net)}
                  {slip.paid_on &&
                    ` · ${t("Paid on {{date}}", { date: formatDate(slip.paid_on) })}`}
                </span>
                <Button variant="outline" size="sm" onClick={() => onOpen(slip)}>
                  {t("Open payslip")}
                </Button>
              </li>
            ))}
          </ul>
        ) : (
          <Quiet>{t("No payslips yet. They appear when a month is final.")}</Quiet>
        )}
      </Section>
      <Section
        title={t("My days")}
        actions={<MonthPicker month={month} onChange={setMonth} />}
      >
        {!mine.data ? (
          <Loading />
        ) : mine.data.days.length ? (
          <ul className="flex flex-col gap-2">
            {mine.data.days.map((duty) => (
              <DutyLine key={duty.id} duty={duty} now={now} showDay />
            ))}
          </ul>
        ) : (
          <Quiet>{t("No shifts in this month so far.")}</Quiet>
        )}
      </Section>
      {mine.data && (
        <Section title={t("My leave in {{year}}", { year: mine.data.year })}>
          <LeaveTable rows={mine.data.leave} />
        </Section>
      )}
      {leaving && (
        <Dialog open onOpenChange={(open) => !open && setLeaving(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>{t("Are you leaving now?")}</DialogTitle>
              <DialogDescription>
                {t("Your shift ends at {{time}}. You cannot undo this yourself.", {
                  time: formatTime(leaving.end),
                })}
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button variant="outline" onClick={() => setLeaving(null)}>
                {t("Go back")}
              </Button>
              <Button
                disabled={press.isPending}
                onClick={() => press.mutate({ id: leaving.id, step: "leave" })}
              >
                {t("I am leaving")}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
}

function LeaveTable({ rows }: { rows: LeaveLeft[] }) {
  const t = useT();
  return (
    <>
      <div className="overflow-x-auto rounded-lg border bg-card">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b">
              {[t("Type of leave"), t("Days a year"), t("Approved"), t("Left")].map(
                (title) => (
                  <th key={title} scope="col" className="p-2 text-left font-medium">
                    {title}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.kind} className="border-b last:border-b-0">
                <th scope="row" className="p-2 text-left font-medium">
                  {t(KINDS[row.kind])}
                </th>
                <td className="p-2">{row.days ?? "–"}</td>
                <td className="p-2">{row.used}</td>
                <td className="p-2">
                  <Left row={row} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <LeaveNote />
    </>
  );
}

export function Left({ row }: { row: LeaveLeft }) {
  const t = useT();
  if (row.left === null) return "–";
  if (row.left >= 0) return row.left;
  return (
    <Badge variant="amber">{t("{{number}} over", { number: -row.left })}</Badge>
  );
}

export function LeaveNote() {
  const t = useT();
  return (
    <p className="text-sm text-muted-foreground">
      {t("Every calendar day of approved leave counts, also days off. Days left over are not carried to the next year. This is only information: it does not stop leave from being approved on the Staff duty page, and going over does not cut pay.")}
    </p>
  );
}
