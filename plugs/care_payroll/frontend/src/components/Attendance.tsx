import { useState } from "react";
import { toast } from "sonner";

import {
  ErrorState,
  Labelled,
  Loading,
  MonthPicker,
  Quiet,
  Section,
} from "@/components/Common";
import { DutyLine } from "@/components/DutyLine";
import { MarkDialog } from "@/components/MarkDialog";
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
import { payrollPath } from "@/lib/api";
import { formatDay, shiftDay } from "@/lib/format";
import { byWard } from "@/lib/pay";
import { useApi, usePayroll, useT, useWrite } from "@/lib/payroll";
import type { DayBoard, Duty } from "@/types";

export function Attendance() {
  const t = useT();
  const { facilityId, config } = usePayroll();
  const [day, setDay] = useState(config.today);
  const [marking, setMarking] = useState<Duty[] | null>(null);
  const [rules, setRules] = useState(false);
  const board = useApi<DayBoard>(
    payrollPath(facilityId, `attendance/?day=${day}`),
    { refetchInterval: 60_000 },
  );
  const duties = board.data?.duties ?? [];
  const count = (test: (duty: Duty) => boolean) => duties.filter(test).length;
  const open = duties.filter(
    (duty) => duty.can_mark && duty.state === "not_marked",
  );
  return (
    <>
      <Section
        title={day === config.today ? t("Today") : formatDay(day)}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDay(shiftDay(day, -1))}
            >
              {t("Day before")}
            </Button>
            <Input
              type="date"
              aria-label={t("Day")}
              className="min-w-36 max-w-44 grow"
              value={day}
              onChange={(event) => event.target.value && setDay(event.target.value)}
            />
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDay(shiftDay(day, 1))}
            >
              {t("Next day")}
            </Button>
            <Button variant="outline" size="sm" onClick={() => setRules(true)}>
              {t("Time rules")}
            </Button>
          </div>
        }
      >
        {board.error ? (
          <ErrorState error={board.error} retry={() => void board.refetch()} />
        ) : !board.data ? (
          <Loading />
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="green">
                {t("Came: {{number}}", {
                  number: count((d) => ["worked", "half"].includes(d.state)),
                })}
              </Badge>
              <Badge variant="amber">
                {t("Late: {{number}}", { number: count((d) => d.late) })}
              </Badge>
              <Badge variant="danger">
                {t("Not here yet: {{number}}", {
                  number: count((d) => d.state === "missing"),
                })}
              </Badge>
              <Badge variant="danger">
                {t("Absent: {{number}}", {
                  number: count((d) => d.state === "absent"),
                })}
              </Badge>
              <Badge variant="yellow">
                {t("Not marked: {{number}}", {
                  number: count((d) => d.state === "not_marked"),
                })}
              </Badge>
              {open.length > 1 && (
                <Button size="sm" variant="outline" onClick={() => setMarking(open)}>
                  {t("Mark all that are not marked")}
                </Button>
              )}
            </div>
            <p className="text-sm text-muted-foreground">
              {t("A night shift belongs to the day it starts. Today also shows last night's shifts that are still on.")}
            </p>
            {!duties.length && <Quiet>{t("No shifts on this day.")}</Quiet>}
            <div className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,24rem),1fr))] items-start gap-4">
              {byWard(duties).map((ward) => (
                <div key={ward.id} className="flex flex-col gap-2">
                  <h3 className="text-base leading-6 font-semibold">
                    {ward.name ?? t("No ward")}
                  </h3>
                  <ul className="flex flex-col gap-2">
                    {ward.duties.map((duty) => (
                      <DutyLine
                        key={duty.id}
                        duty={duty}
                        now={board.data.now}
                        showName
                      >
                        {duty.can_mark && (
                          <Button
                            size="sm"
                            variant="outline"
                            aria-label={`${duty.version ? t("Correct") : t("Mark")}: ${duty.user.name}`}
                            onClick={() => setMarking([duty])}
                          >
                            {duty.version ? t("Correct") : t("Mark")}
                          </Button>
                        )}
                      </DutyLine>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
            {board.data.on_leave.length > 0 && (
              <p className="text-sm">
                <b className="font-semibold">{t("On leave:")}</b>{" "}
                {board.data.on_leave.map((person) => person.name).join(", ")}
              </p>
            )}
          </>
        )}
      </Section>
      <Unmarked onMark={setMarking} />
      {marking && (
        <MarkDialog
          key={marking.map((duty) => duty.id).join()}
          duties={marking}
          onClose={() => setMarking(null)}
        />
      )}
      {rules && <Rules onClose={() => setRules(false)} />}
    </>
  );
}

/** Pay cannot be made final quietly while these are open. */
function Unmarked({ onMark }: { onMark: (duties: Duty[]) => void }) {
  const t = useT();
  const { facilityId, config } = usePayroll();
  const [month, setMonth] = useState(config.today.slice(0, 7));
  const list = useApi<{ total: number; duties: Duty[] }>(
    payrollPath(facilityId, `attendance/unmarked/?month=${month}`),
  );
  const open = (list.data?.duties ?? []).filter((duty) => duty.can_mark);
  return (
    <Section
      title={t("Finished shifts not marked")}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <MonthPicker month={month} onChange={setMonth} />
          {open.length > 1 && (
            <Button size="sm" variant="outline" onClick={() => onMark(open)}>
              {t("Mark {{number}} together", { number: open.length })}
            </Button>
          )}
        </div>
      }
    >
      {list.error ? (
        <ErrorState error={list.error} retry={() => void list.refetch()} />
      ) : !list.data ? (
        <Loading />
      ) : !list.data.total ? (
        <Quiet>{t("Every finished shift in this month is marked.")}</Quiet>
      ) : (
        <>
          {list.data.total > list.data.duties.length && (
            <p className="text-sm">
              {t("Showing the first {{shown}} of {{total}}.", {
                shown: list.data.duties.length,
                total: list.data.total,
              })}
            </p>
          )}
          <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,24rem),1fr))] gap-2">
            {list.data.duties.map((duty) => (
              <DutyLine key={duty.id} duty={duty} now={duty.end} showName showDay>
                {duty.can_mark && (
                  <Button
                    size="sm"
                    variant="outline"
                    aria-label={`${t("Mark")}: ${duty.user.name}, ${formatDay(duty.start)}`}
                    onClick={() => onMark([duty])}
                  >
                    {t("Mark")}
                  </Button>
                )}
              </DutyLine>
            ))}
          </ul>
        </>
      )}
    </Section>
  );
}

function Rules({ onClose }: { onClose: () => void }) {
  const t = useT();
  const { config } = usePayroll();
  const [early, setEarly] = useState(String(config.early_minutes));
  const [grace, setGrace] = useState(String(config.grace_minutes));
  const save = useWrite(
    (body: object) => ({ path: "attendance/rules/", body }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("Time rules")}</DialogTitle>
          <DialogDescription>
            {t("For presses from now on. Being late or leaving early does not cut pay by itself.")}
          </DialogDescription>
        </DialogHeader>
        <Labelled text={t("Minutes before the shift that people can press I have arrived")}>
          {(id) => (
            <Input
              id={id}
              type="number"
              min={0}
              max={240}
              value={early}
              onChange={(event) => setEarly(event.target.value)}
            />
          )}
        </Labelled>
        <Labelled text={t("Minutes late, or early to leave, that still count as on time")}>
          {(id) => (
            <Input
              id={id}
              type="number"
              min={0}
              max={120}
              value={grace}
              onChange={(event) => setGrace(event.target.value)}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={!early || !grace || save.isPending}
            onClick={() =>
              save.mutate({
                early_minutes: Number(early),
                grace_minutes: Number(grace),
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
