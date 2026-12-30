import { useState } from "react";
import { toast } from "sonner";

import {
  Choice,
  ErrorState,
  Labelled,
  Loading,
  Quiet,
  Section,
  Tick,
} from "@/components/Common";
import { LegalSetup } from "@/components/LegalSetup";
import { StaffDetails } from "@/components/StaffDetails";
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
import { formatDate } from "@/lib/format";
import { lineApplies, money, salaryOn } from "@/lib/pay";
import { useApi, usePayroll, useT, useWrite } from "@/lib/payroll";
import type { PayLine, PayPerson, People } from "@/types";

const worth = (line: Pick<PayLine, "is_percent">, value: string) =>
  line.is_percent ? `${value}%` : money(value);

export function PaySetup() {
  const t = useT();
  const { facilityId, config } = usePayroll();
  const can = config.permissions.manage;
  const [line, setLine] = useState<Partial<PayLine> | null>(null);
  const [person, setPerson] = useState<string | null>(null);
  const [details, setDetails] = useState<string | null>(null);
  const list = useApi<People>(payrollPath(facilityId, "people/"));
  if (list.error)
    return <ErrorState error={list.error} retry={() => void list.refetch()} />;
  if (!list.data) return <Loading />;
  const { lines, people } = list.data;
  const chosen = people.find((row) => row.id === person);
  const detailed = people.find((row) => row.id === details);
  return (
    <>
      <LegalSetup />
      <Section
        title={t("Regular additions and deductions")}
        actions={
          can && (
            <Button size="sm" onClick={() => setLine({})}>
              {t("Add a line")}
            </Button>
          )
        }
      >
        <p className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
          {t("For allowances, loans, food or a uniform. PF, ESI and taxes are above, so do not add lines for them here.")}
        </p>
        {lines.length ? (
          <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,18rem),1fr))] gap-3">
            {lines.map((row) => (
              <li
                key={row.id}
                className="flex items-center justify-between gap-2 rounded-lg border bg-card p-3 text-sm"
              >
                <span>
                  <b className="block font-semibold">{row.name}</b>
                  {row.direction === "add" ? t("Add") : t("Deduct")}{" "}
                  {worth(row, row.value)}
                  <span className="block text-muted-foreground">
                    {row.for_everyone
                      ? t("Everyone, unless changed for a person")
                      : t("Only people you choose")}
                  </span>
                </span>
                {can && (
                  <Button
                    size="sm"
                    variant="outline"
                    aria-label={`${t("Change")}: ${row.name}`}
                    onClick={() => setLine(row)}
                  >
                    {t("Change")}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <Quiet>{t("No lines yet.")}</Quiet>
        )}
      </Section>
      <Section title={t("Salaries")}>
        <div className="overflow-x-auto rounded-lg border bg-card">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b">
                {[t("Name"), t("Monthly salary"), t("Since"), t("Lines"), t("Change")].map(
                  (title) => (
                    <th key={title} scope="col" className="p-2 text-left font-medium">
                      {title}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {people.map((row) => {
                const now = salaryOn(row, config.today);
                const next = row.salaries.find((s) => s.start > config.today);
                return (
                  <tr key={row.id} className="border-b last:border-b-0">
                    <th scope="row" className="p-2 text-left font-medium">
                      {row.name}{" "}
                      {!row.here && (
                        <Badge variant="secondary">{t("No longer here")}</Badge>
                      )}
                      <span className="block font-normal text-muted-foreground">
                        {row.jobs.join(", ")}
                      </span>
                    </th>
                    <td className="p-2">
                      {!now ? (
                        <Badge variant="yellow">{t("Not entered")}</Badge>
                      ) : Number(now.amount) ? (
                        money(now.amount)
                      ) : (
                        t("Pay stopped")
                      )}
                      {next && (
                        <span className="block text-muted-foreground">
                          {t("{{amount}} from {{date}}", {
                            amount: money(next.amount),
                            date: formatDate(next.start),
                          })}
                        </span>
                      )}
                    </td>
                    <td className="p-2 whitespace-nowrap">
                      {now ? formatDate(now.start) : "–"}
                    </td>
                    <td className="p-2">
                      {lines
                        .filter((item) => lineApplies(row, item))
                        .map((item) => item.name)
                        .join(", ") || "–"}
                    </td>
                    <td className="p-2">
                      {can && row.id !== config.user ? (
                        <div className="flex gap-2">
                          <Button
                            size="sm"
                            variant="outline"
                            aria-label={`${t("Change")}: ${row.name}`}
                            onClick={() => setPerson(row.id)}
                          >
                            {t("Change")}
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            aria-label={`${t("Bank and tax")}: ${row.name}`}
                            onClick={() => setDetails(row.id)}
                          >
                            {t("Bank and tax")}
                          </Button>
                        </div>
                      ) : (
                        can && (
                          <span className="text-muted-foreground">
                            {t("Someone else does yours")}
                          </span>
                        )
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Section>
      {line && <LineDialog line={line} onClose={() => setLine(null)} />}
      {detailed && (
        <StaffDetails person={detailed} onClose={() => setDetails(null)} />
      )}
      {chosen && (
        <PersonDialog
          person={chosen}
          lines={lines}
          onClose={() => setPerson(null)}
        />
      )}
    </>
  );
}

function LineDialog({
  line,
  onClose,
}: {
  line: Partial<PayLine>;
  onClose: () => void;
}) {
  const t = useT();
  const [draft, setDraft] = useState({
    name: line.name ?? "",
    direction: line.direction ?? "deduct",
    is_percent: line.is_percent ?? false,
    value: line.value ?? "",
    for_everyone: line.for_everyone ?? false,
    is_taxable: line.is_taxable ?? true,
    is_wages: line.is_wages ?? false,
  });
  const done = () => {
    toast.success(t("Saved"));
    onClose();
  };
  const save = useWrite(
    (body: typeof draft) => ({
      path: line.id ? `lines/${line.id}/` : "lines/",
      method: line.id ? "PUT" : "POST",
      body,
    }),
    done,
  );
  const remove = useWrite(
    (id: string) => ({ path: `lines/${id}/`, method: "DELETE" }),
    done,
  );
  const set = (change: Partial<typeof draft>) => setDraft({ ...draft, ...change });
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{line.id ? t("Change line") : t("Add a line")}</DialogTitle>
          <DialogDescription>
            {t("Changes every month that is not final yet.")}
          </DialogDescription>
        </DialogHeader>
        <Labelled text={t("Name on the payslip")}>
          {(id) => (
            <Input
              id={id}
              maxLength={60}
              value={draft.name}
              onChange={(event) => set({ name: event.target.value })}
            />
          )}
        </Labelled>
        <div className="grid grid-cols-2 gap-3">
          <Labelled text={t("Add or deduct")}>
            {(id) => (
              <Choice
                id={id}
                value={draft.direction}
                onChange={(value) =>
                  set({ direction: value as PayLine["direction"] })
                }
                options={{ add: t("Add"), deduct: t("Deduct") }}
              />
            )}
          </Labelled>
          <Labelled text={t("How it is set")}>
            {(id) => (
              <Choice
                id={id}
                value={draft.is_percent ? "percent" : "fixed"}
                onChange={(value) => set({ is_percent: value === "percent" })}
                options={{
                  fixed: t("Fixed amount"),
                  percent: t("Percent of salary"),
                }}
              />
            )}
          </Labelled>
        </div>
        <Labelled
          text={draft.is_percent ? t("Percent") : t("Amount in rupees")}
          hint={
            draft.is_percent
              ? t("Of the salary left after unpaid days.")
              : t("The same every month, also with unpaid days.")
          }
        >
          {(id) => (
            <Input
              id={id}
              type="number"
              min={0}
              max={draft.is_percent ? 100 : undefined}
              step={draft.is_percent ? "0.001" : "0.01"}
              value={draft.value}
              onChange={(event) => set({ value: event.target.value })}
            />
          )}
        </Labelled>
        <Tick
          text={t("For everyone. You can still leave out or change one person.")}
          checked={draft.for_everyone}
          onChange={(for_everyone) => set({ for_everyone })}
        />
        {draft.direction === "add" && (
          <>
            <Tick
              text={t("Income. Leave empty for costs paid back, such as travel.")}
              checked={draft.is_taxable}
              onChange={(is_taxable) =>
                set({ is_taxable, is_wages: draft.is_wages && is_taxable })
              }
            />
            {draft.is_taxable && (
              <Tick
                text={t("Counts like basic pay for PF and ESI, such as dearness allowance")}
                checked={draft.is_wages}
                onChange={(is_wages) => set({ is_wages })}
              />
            )}
          </>
        )}
        <DialogFooter>
          {line.id && (
            <Button
              variant="destructive"
              disabled={remove.isPending}
              onClick={() => remove.mutate(line.id!)}
            >
              {t("Stop using this line")}
            </Button>
          )}
          <Button
            disabled={!draft.name.trim() || draft.value === "" || save.isPending}
            onClick={() => save.mutate(draft)}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function PersonDialog({
  person,
  lines,
  onClose,
}: {
  person: PayPerson;
  lines: PayLine[];
  onClose: () => void;
}) {
  const t = useT();
  const { config } = usePayroll();
  const [amount, setAmount] = useState("");
  const [start, setStart] = useState(`${config.today.slice(0, 7)}-01`);
  const [basic, setBasic] = useState("");
  const saved = () => toast.success(t("Saved"));
  const add = useWrite(
    (body: { amount: string }) => ({
      path: "salaries/",
      body: { ...body, user: person.id, start, basic_percent: basic || null },
    }),
    () => {
      saved();
      setAmount("");
    },
  );
  const remove = useWrite(
    (id: string) => ({ path: `salaries/${id}/`, method: "DELETE" }),
    saved,
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{person.name}</DialogTitle>
          <DialogDescription>
            {t("Months that are already final do not change.")}
          </DialogDescription>
        </DialogHeader>
        <div className="flex max-h-[60vh] flex-col gap-4 overflow-y-auto p-1">
          <h3 className="text-base leading-6 font-semibold">{t("Monthly salary")}</h3>
          {person.salaries.length > 0 && (
            <ul className="flex flex-col gap-1 text-sm">
              {person.salaries.map((row) => (
                <li key={row.id} className="flex items-center justify-between gap-2">
                  <span>
                    {t("From {{date}}:", { date: formatDate(row.start) })}{" "}
                    {Number(row.amount) ? money(row.amount) : t("Pay stopped")}
                    {row.basic_percent &&
                      ` (${t("{{percent}}% basic", { percent: row.basic_percent })})`}
                    {row.by && (
                      <span className="text-muted-foreground">
                        {" · "}
                        {t("by {{name}}", { name: row.by })}
                      </span>
                    )}
                  </span>
                  <RemoveSalary
                    text={`${t("Remove")}: ${formatDate(row.start)}`}
                    pending={remove.isPending}
                    onRemove={() => remove.mutate(row.id)}
                  />
                </li>
              ))}
            </ul>
          )}
          <div className="grid grid-cols-2 gap-3">
            <Labelled text={t("New salary a month")}>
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
            <Labelled text={t("From")}>
              {(id) => (
                <Input
                  id={id}
                  type="date"
                  value={start}
                  onChange={(event) => setStart(event.target.value)}
                />
              )}
            </Labelled>
          </div>
          <Labelled
            text={t("Basic pay, percent of the salary (optional)")}
            hint={t("Empty: the usual percent of the hospital.")}
          >
            {(id) => (
              <Input
                id={id}
                type="number"
                min={1}
                max={100}
                value={basic}
                onChange={(event) => setBasic(event.target.value)}
              />
            )}
          </Labelled>
          <p className="text-sm text-muted-foreground">
            {t("For someone who joins, use the first working day. For someone who leaves, choose the day after the last one and press Stop pay.")}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              disabled={!(Number(amount) > 0) || !start || add.isPending}
              onClick={() => add.mutate({ amount })}
            >
              {t("Save salary")}
            </Button>
            {person.salaries.length > 0 && (
              <Button
                variant="outline"
                disabled={!start || add.isPending}
                onClick={() => add.mutate({ amount: "0" })}
              >
                {start
                  ? t("Stop pay from {{date}}", { date: formatDate(start) })
                  : t("Stop pay")}
              </Button>
            )}
          </div>
          {lines.length > 0 && (
            <h3 className="text-base leading-6 font-semibold">
              {t("Regular additions and deductions")}
            </h3>
          )}
          {lines.map((line) => (
            <PersonLine
              key={`${line.id}-${JSON.stringify(person.lines[line.id] ?? null)}`}
              line={line}
              person={person}
            />
          ))}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Close")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Asks once more in place: a dialog inside a dialog is hard to follow. */
function RemoveSalary({
  text,
  pending,
  onRemove,
}: {
  text: string;
  pending: boolean;
  onRemove: () => void;
}) {
  const t = useT();
  const [sure, setSure] = useState(false);
  return (
    <Button
      size="sm"
      variant={sure ? "destructive" : "outline"}
      aria-label={sure ? undefined : text}
      disabled={pending}
      onBlur={() => setSure(false)}
      onClick={() => (sure ? onRemove() : setSure(true))}
    >
      {sure ? t("Yes, remove") : t("Remove")}
    </Button>
  );
}

function PersonLine({ line, person }: { line: PayLine; person: PayPerson }) {
  const t = useT();
  const own = person.lines[line.id];
  const [value, setValue] = useState(own?.value ?? "");
  const [applies, setApplies] = useState(lineApplies(person, line));
  const save = useWrite(
    (body: { applies: boolean | null; value: string | null }) => ({
      path: `people/${person.id}/line/`,
      body: { line: line.id, ...body },
    }),
    () => toast.success(t("Saved")),
  );
  return (
    <fieldset className="flex flex-col gap-2 rounded-lg border p-3 text-sm">
      <legend className="px-1 font-medium">
        {line.name} ({worth(line, line.value)})
      </legend>
      <Tick
        text={t("Applies to this person")}
        checked={applies}
        onChange={setApplies}
      />
      {applies && (
        <Labelled
          text={
            line.is_percent ? t("Own percent (optional)") : t("Own amount (optional)")
          }
        >
          {(id) => (
            <Input
              id={id}
              type="number"
              min={0}
              step={line.is_percent ? "0.001" : "0.01"}
              value={value}
              onChange={(event) => setValue(event.target.value)}
            />
          )}
        </Labelled>
      )}
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="outline"
          disabled={save.isPending}
          onClick={() =>
            save.mutate({ applies, value: applies && value !== "" ? value : null })
          }
        >
          {t("Save")}
        </Button>
        {own && (
          <Button
            size="sm"
            variant="outline"
            disabled={save.isPending}
            onClick={() => save.mutate({ applies: null, value: null })}
          >
            {t("Back to the usual setting")}
          </Button>
        )}
      </div>
    </fieldset>
  );
}
