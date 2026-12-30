import { useState } from "react";
import { toast } from "sonner";

import {
  Choice,
  ErrorState,
  Labelled,
  Loading,
  MonthPicker,
  Quiet,
  Section,
  Tick,
} from "@/components/Common";
import { Formula } from "@/components/PayslipView";
import { Returns } from "@/components/Returns";
import { ReasonDialog } from "@/components/ReasonDialog";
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
import { closeWhenStale, payrollPath } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";
import { download, METHODS, money, monthName, monthRows, toCsv } from "@/lib/pay";
import { useApi, usePayroll, useT, useWrite } from "@/lib/payroll";
import type { Extra, Month, People, Slip } from "@/types";

export function PayMonth({
  month,
  onMonth,
  onOpen,
}: {
  month: string;
  onMonth: (month: string) => void;
  onOpen: (slip: Slip) => void;
}) {
  const t = useT();
  const { facilityId, config } = usePayroll();
  const can = config.permissions.manage;
  const [dialog, setDialog] = useState<"final" | "extra" | null>(null);
  const [paying, setPaying] = useState<Slip[] | null>(null);
  const list = useApi<Month>(payrollPath(facilityId, `months/${month}/`));
  const reopen = useWrite(
    (reason: string) => ({ path: `months/${month}/reopen/`, body: { reason } }),
    () => toast.success(t("The month is open again")),
  );
  const undo = useWrite(
    (body: { slip: string; reason: string }) => ({
      path: `months/${month}/unpaid/`,
      body,
    }),
    () => toast.success(t("Payment taken back")),
  );
  const data = list.data;
  const slips = data?.slips ?? [];
  const final = data?.final;
  const waiting = slips.filter((slip) => slip.id && !slip.paid_on);
  const below = slips.filter((slip) => Number(slip.net) < 0);
  const untold = slips.filter((slip) => slip.legal?.tax?.gaps.length);
  const unmarked = slips.reduce((sum, slip) => sum + slip.days.not_marked, 0);
  return (
    <>
      <Section
        title={t("Pay for the month")}
        actions={<MonthPicker month={month} onChange={onMonth} />}
      >
        {list.error ? (
          <ErrorState error={list.error} retry={() => void list.refetch()} />
        ) : !data ? (
          <Loading />
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm">
                <Badge variant={final ? "green" : "yellow"}>
                  {final ? t("Final") : t("Draft")}
                </Badge>{" "}
                {final
                  ? t("Made final by {{name}}, {{date}}", {
                      name: final.by ?? "–",
                      date: formatDateTime(final.at),
                    })
                  : t("Changes with salaries, leave and attendance until it is final.")}
              </p>
              <div className="flex flex-wrap gap-2">
                {slips.length > 0 && (
                  <Button
                    variant="outline"
                    onClick={() =>
                      download(
                        `pay-${month}${final ? "" : "-draft"}.csv`,
                        toCsv(monthRows(slips, t)),
                      )
                    }
                  >
                    {t("Download for Excel (CSV)")}
                  </Button>
                )}
                {can && final && (
                  <ReasonDialog
                    action={t("Reopen month")}
                    note={t("Staff no longer see these payslips until the month is final again. The old ones are kept.")}
                    destructive
                    pending={reopen.isPending}
                    onConfirm={(reason) => reopen.mutate(reason)}
                  />
                )}
                {can && waiting.length > 0 && (
                  <Button onClick={() => setPaying(waiting)}>
                    {t("Mark all as paid")}
                  </Button>
                )}
                {can && !final && slips.length > 0 && (
                  <Button
                    disabled={!!data.not_yet || below.length > 0 || untold.length > 0}
                    onClick={() => setDialog("final")}
                  >
                    {t("Make final")}
                  </Button>
                )}
              </div>
            </div>
            <Notes data={data} unmarked={unmarked} below={below} untold={untold} />
            {slips.length ? (
              <div className="overflow-x-auto rounded-lg border bg-card">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b">
                      {[
                        t("Name"),
                        t("Unpaid days"),
                        t("Not marked"),
                        t("Salary"),
                        t("Cut"),
                        t("Added"),
                        t("Deducted"),
                        t("To pay"),
                        t("Paid"),
                        t("Actions"),
                      ].map((title) => (
                        <th
                          key={title}
                          scope="col"
                          className="p-2 text-left font-medium whitespace-nowrap"
                        >
                          {title}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {slips.map((slip) => (
                      <tr key={slip.user.id} className="border-b">
                        <th scope="row" className="p-2 text-left font-medium">
                          {slip.user.name}
                        </th>
                        <td className="p-2">
                          {slip.days.unpaid}{" "}
                          <span className="text-muted-foreground">
                            {t("of {{days}}", { days: slip.days.employed })}
                          </span>
                        </td>
                        <td className="p-2">{slip.days.not_marked || "–"}</td>
                        <td className="p-2 whitespace-nowrap">{money(slip.salary)}</td>
                        <td className="p-2 whitespace-nowrap">{money(slip.cut)}</td>
                        <td className="p-2 whitespace-nowrap">{money(slip.added)}</td>
                        <td className="p-2 whitespace-nowrap">
                          {money(slip.deducted)}
                        </td>
                        <td className="p-2 font-semibold whitespace-nowrap">
                          {money(slip.net)}
                        </td>
                        <td className="p-2 whitespace-nowrap">
                          {slip.paid_on
                            ? `${formatDate(slip.paid_on)}, ${t(METHODS[slip.paid_method ?? "other"])}`
                            : t("No")}
                        </td>
                        <td className="p-2">
                          <div className="flex gap-2">
                            <Button
                              size="sm"
                              variant="outline"
                              aria-label={`${t("Open payslip")}: ${slip.user.name}`}
                              onClick={() => onOpen(slip)}
                            >
                              {t("Open")}
                            </Button>
                            {can && slip.id && !slip.paid_on && (
                              <Button
                                size="sm"
                                variant="outline"
                                aria-label={`${t("Mark as paid")}: ${slip.user.name}`}
                                onClick={() => setPaying([slip])}
                              >
                                {t("Mark as paid")}
                              </Button>
                            )}
                            {can && slip.id && slip.paid_on && (
                              <ReasonDialog
                                action={t("Not paid")}
                                note={t("Takes back the payment record. No money moves.")}
                                size="sm"
                                pending={undo.isPending}
                                onConfirm={(reason) =>
                                  undo.mutate({ slip: slip.id!, reason })
                                }
                              />
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                  <tfoot>
                    <tr>
                      <th
                        scope="row"
                        colSpan={7}
                        className="p-2 text-left font-semibold"
                      >
                        {t("Total to pay, {{number}} people", { number: slips.length })}
                      </th>
                      <td
                        colSpan={3}
                        className="p-2 font-semibold whitespace-nowrap"
                      >
                        {money(data.net)}
                      </td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            ) : (
              <Quiet>
                {t("Nobody has a salary in this month. Enter salaries under Pay settings.")}
              </Quiet>
            )}
            <div className="text-sm">
              <Formula />
            </div>
          </>
        )}
      </Section>
      {final && can && <Returns month={month} />}
      {data && !final && (
        <Extras
          rows={data.adjustments ?? []}
          onAdd={can ? () => setDialog("extra") : undefined}
        />
      )}
      {!!data?.earlier.length && (
        <Section title={t("Reopened before")}>
          <ul className="flex flex-col gap-1 text-sm">
            {data.earlier.map((old) => (
              <li key={old.reopened_at}>
                {t("Final by {{first}}, {{final}}. Reopened by {{second}}, {{open}}: {{reason}}", {
                  first: old.final_by ?? "–",
                  final: formatDateTime(old.final_at),
                  second: old.reopened_by ?? "–",
                  open: formatDateTime(old.reopened_at),
                  reason: old.reason,
                })}
              </li>
            ))}
          </ul>
        </Section>
      )}
      {dialog === "final" && data?.stamp && (
        <FinalDialog
          month={month}
          stamp={data.stamp}
          net={data.net}
          people={slips.length}
          unmarked={unmarked}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === "extra" && (
        <ExtraDialog
          month={month}
          onClose={() => setDialog(null)}
        />
      )}
      {paying && (
        <PaidDialog month={month} slips={paying} onClose={() => setPaying(null)} />
      )}
    </>
  );
}

/** What someone should look at before the month is made final. */
function Notes({
  data,
  unmarked,
  below,
  untold,
}: {
  data: Month;
  unmarked: number;
  below: Slip[];
  untold: Slip[];
}) {
  const t = useT();
  const notes = data.final
    ? [
        data.final.unmarked > 0 &&
          t("{{number}} shifts were not marked and were paid as worked: {{note}}", {
            number: data.final.unmarked,
            note: data.final.note,
          }),
      ]
    : [
        data.not_yet &&
          t("Cannot be made final yet: {{why}}", { why: data.not_yet }),
        unmarked > 0 &&
          t("Shifts not marked: {{number}}. They count as worked in this draft. Someone who marks attendance should check them first.", {
            number: unmarked,
          }),
        below.length > 0 &&
          t("Pay is below zero for {{names}}. Change their deductions first.", {
            names: below.map((slip) => slip.user.name).join(", "),
          }),
        untold.length > 0 &&
          t("Income tax needs the pay and tax since April for {{names}}. Enter them under Pay settings, Bank and tax.", {
            names: untold.map((slip) => slip.user.name).join(", "),
          }),
        !!data.without_salary?.length &&
          t("Have shifts on days with no salary entered, so those days are not paid: {{names}}", {
            names: data.without_salary.join(", "),
          }),
      ];
  const shown = notes.filter((note) => note !== false && !!note);
  if (!shown.length) return null;
  return (
    <ul className="flex flex-col gap-1 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
      {shown.map((note) => (
        <li key={String(note)}>{note}</li>
      ))}
    </ul>
  );
}

function Extras({ rows, onAdd }: { rows: Extra[]; onAdd?: () => void }) {
  const t = useT();
  const { config } = usePayroll();
  const remove = useWrite(
    (id: string) => ({ path: `adjustments/${id}/`, method: "DELETE" }),
    () => toast.success(t("Removed")),
  );
  return (
    <Section
      title={t("Only this month")}
      actions={
        onAdd && (
          <Button size="sm" variant="outline" onClick={onAdd}>
            {t("Add or deduct once")}
          </Button>
        )
      }
    >
      {rows.length ? (
        <ul className="flex flex-col gap-2">
          {rows.map((row) => (
            <li
              key={row.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-card p-3 text-sm"
            >
              <span>
                <b className="block font-semibold">{row.user.name}</b>
                {row.direction === "add"
                  ? t("Add {{amount}}", { amount: money(row.amount) })
                  : t("Deduct {{amount}}", { amount: money(row.amount) })}
                : {row.note}
                {row.by && (
                  <span className="text-muted-foreground">
                    {" · "}
                    {t("by {{name}}", { name: row.by })}
                  </span>
                )}
              </span>
              {onAdd && row.user.id !== config.user && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={remove.isPending}
                  aria-label={`${t("Remove")}: ${row.user.name}, ${row.note}`}
                  onClick={() => remove.mutate(row.id)}
                >
                  {t("Remove")}
                </Button>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <Quiet>{t("No one-off amounts, such as a bonus or an advance.")}</Quiet>
      )}
    </Section>
  );
}

function FinalDialog({
  month,
  stamp,
  net,
  people,
  unmarked,
  onClose,
}: {
  month: string;
  stamp: string;
  net: string;
  people: number;
  unmarked: number;
  onClose: () => void;
}) {
  const t = useT();
  const [note, setNote] = useState("");
  const send = useWrite(
    (body: object) => ({ path: `months/${month}/finalise/`, body }),
    () => {
      toast.success(t("The month is final"));
      onClose();
    },
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {t("Make {{month}} final?", { month: monthName(month) })}
          </DialogTitle>
          <DialogDescription>
            {t("{{people}} people, {{amount}} in total. Staff can then see their own payslip. Later changes to salary, leave or attendance do not change this month.", {
              people,
              amount: money(net),
            })}
          </DialogDescription>
        </DialogHeader>
        {unmarked > 0 && (
          <Labelled
            text={t("{{number}} shifts are not marked. Why should they be paid as worked?", {
              number: unmarked,
            })}
            hint={t("If someone did not come, go back and have the shift marked as absent instead.")}
          >
            {(id) => (
              <Textarea
                id={id}
                maxLength={500}
                value={note}
                onChange={(event) => setNote(event.target.value)}
              />
            )}
          </Labelled>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={(unmarked > 0 && !note.trim()) || send.isPending}
            onClick={() =>
              // A 409 closes this, so that the new numbers are looked at first.
              send.mutate({ stamp, note: note.trim() }, closeWhenStale(onClose))
            }
          >
            {unmarked > 0 ? t("Pay them and make final") : t("Make final")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function ExtraDialog({
  month,
  onClose,
}: {
  month: string;
  onClose: () => void;
}) {
  const t = useT();
  const { facilityId, config } = usePayroll();
  // Not only those paid this month: someone who left may still be owed something.
  const list = useApi<People>(payrollPath(facilityId, "people/"));
  const people = (list.data?.people ?? []).filter(
    (person) => person.id !== config.user && person.salaries.length > 0,
  );
  const [user, setUser] = useState("");
  const [direction, setDirection] = useState("add");
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [taxable, setTaxable] = useState(true);
  const send = useWrite(
    (body: object) => ({ path: "adjustments/", body }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {t("Add or deduct once, {{month}}", { month: monthName(month) })}
          </DialogTitle>
        </DialogHeader>
        {list.error && (
          <ErrorState error={list.error} retry={() => void list.refetch()} />
        )}
        <Labelled text={t("Person")}>
          {(id) => (
            <Choice
              id={id}
              value={user}
              onChange={setUser}
              options={Object.fromEntries(
                people.map((person) => [
                  person.id,
                  `${person.name} (${person.username})`,
                ]),
              )}
            />
          )}
        </Labelled>
        <div className="grid grid-cols-2 gap-3">
          <Labelled text={t("Add or deduct")}>
            {(id) => (
              <Choice
                id={id}
                value={direction}
                onChange={setDirection}
                options={{ add: t("Add"), deduct: t("Deduct") }}
              />
            )}
          </Labelled>
          <Labelled text={t("Amount in rupees")}>
            {(id) => (
              <Input
                id={id}
                type="number"
                min={0}
                step="0.01"
                value={amount}
                onChange={(event) => setAmount(event.target.value)}
              />
            )}
          </Labelled>
        </div>
        <Labelled
          text={t("What is it for?")}
          hint={t("The person sees this on their payslip.")}
        >
          {(id) => (
            <Input
              id={id}
              maxLength={200}
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          )}
        </Labelled>
        {direction === "add" && (
          <Tick
            text={t("Income. Leave empty for costs paid back, such as travel.")}
            checked={taxable}
            onChange={setTaxable}
          />
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={
              !user || !(Number(amount) > 0) || !note.trim() || send.isPending
            }
            onClick={() => send.mutate({ user, month, direction, amount, note, is_taxable: taxable })}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function PaidDialog({
  month,
  slips,
  onClose,
}: {
  month: string;
  slips: Slip[];
  onClose: () => void;
}) {
  const t = useT();
  const { config } = usePayroll();
  const [on, setOn] = useState(config.today);
  const [method, setMethod] = useState("bank");
  const send = useWrite(
    (body: object) => ({ path: `months/${month}/paid/`, body }),
    () => {
      toast.success(t("Marked as paid"));
      onClose();
    },
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {slips.length === 1
              ? t("Mark {{name}} as paid", { name: slips[0].user.name })
              : t("Mark {{number}} people as paid", { number: slips.length })}
          </DialogTitle>
          <DialogDescription>
            {t("This is only a record. It does not send any money.")}
          </DialogDescription>
        </DialogHeader>
        <Labelled text={t("Paid on")}>
          {(id) => (
            <Input
              id={id}
              type="date"
              max={config.today}
              value={on}
              onChange={(event) => setOn(event.target.value)}
            />
          )}
        </Labelled>
        <Labelled text={t("How")}>
          {(id) => (
            <Choice
              id={id}
              value={method}
              onChange={setMethod}
              options={Object.fromEntries(
                Object.entries(METHODS).map(([key, name]) => [key, t(name)]),
              )}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={!on || on > config.today || send.isPending}
            onClick={() =>
              send.mutate(
                { slips: slips.map((slip) => slip.id), on, method },
                closeWhenStale(onClose),
              )
            }
          >
            {t("Mark as paid")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
