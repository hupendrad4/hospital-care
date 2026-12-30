import { ErrorState, Loading, Section } from "@/components/Common";
import { Button } from "@/components/ui/button";
import { payrollPath } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { download, ITEMS, money, toCsv } from "@/lib/pay";
import { useApi, usePayroll, useT } from "@/lib/payroll";
import type { Returns as Data } from "@/types";

const label = (text: string) => text;

const COLUMNS = {
  pf: {
    uan: label("PF number (UAN)"),
    name: label("Name"),
    gross: label("Pay before deductions"),
    wages: label("PF wages"),
    pension_wages: label("Pension wages"),
    insurance_wages: label("Insurance wages"),
    employee: label("Taken from the person"),
    pension: label("Hospital: pension"),
    fund: label("Hospital: fund"),
    insurance: label("Hospital: insurance"),
    admin: label("Hospital: charges"),
    unpaid_days: label("Unpaid days"),
  },
  esi: {
    number: label("ESI number"),
    name: label("Name"),
    days: label("Days paid"),
    wages: label("ESI wages"),
    employee: label("Taken from the person"),
    employer: label("Hospital share"),
  },
  pt: { name: label("Name"), gross: label("Pay before deductions"), tax: label("Professional tax") },
  tds: {
    pan: label("PAN"),
    name: label("Name"),
    gross: label("Pay before deductions"),
    tax: label("Income tax (TDS)"),
  },
  bank: { name: label("Name"), account: label("Bank account number"), ifsc: label("IFSC"), amount: label("To pay") },
} as const;
type Kind = keyof typeof COLUMNS;
/** The number an office cannot do without. */
const NEEDED: Partial<Record<Kind, string>> = {
  pf: "uan",
  esi: "number",
  tds: "pan",
  bank: "account",
};

/** What to pay to each office after a month is final, and files to do it with. */
export function Returns({ month }: { month: string }) {
  const t = useT();
  const { facilityId } = usePayroll();
  const list = useApi<Data>(payrollPath(facilityId, `months/${month}/returns/`));
  if (list.error)
    return <ErrorState error={list.error} retry={() => void list.refetch()} />;
  if (!list.data) return <Loading />;
  const { rows, totals, due, ecr } = list.data;
  const kinds = (Object.keys(COLUMNS) as Kind[]).filter((kind) => rows[kind].length);
  const save = (kind: Kind) => {
    const columns = COLUMNS[kind];
    download(
      `${kind}-${month}.csv`,
      toCsv([
        Object.values(columns).map((name) => t(name)),
        // Long numbers must stay text, or Excel rounds them.
        ...rows[kind].map((row) =>
          Object.keys(columns).map((key) =>
            /^\d{10,}$/.test(row[key]) || key === "account" ? `="${row[key]}"` : row[key],
          ),
        ),
      ]),
    );
  };
  return (
    <Section title={t("To pay for this month")}>
      <p className="text-sm text-muted-foreground">
        {t("This program does not send anything. Pay on the website of each office, or give the files to your accountant.")}
      </p>
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,18rem),1fr))] gap-3">
        {kinds.map((kind) => {
          const needed = NEEDED[kind];
          const without = needed
            ? rows[kind].filter((row) => !row[needed]).map((row) => row.name)
            : [];
          return (
            <li key={kind} className="flex flex-col gap-2 rounded-lg border bg-card p-3 text-sm">
              <b className="font-semibold">
                {kind === "bank" ? t("Salaries, by bank") : t(ITEMS[kind])}
              </b>
              <span className="text-xl font-semibold">{money(totals[kind].total)}</span>
              {totals[kind].employer && (
                <span>
                  {t("{{own}} from staff, the rest from the hospital", {
                    own: money(totals[kind].employee),
                  })}
                </span>
              )}
              {due[kind] && <span>{t("Pay by {{date}}", { date: formatDate(due[kind]!) })}</span>}
              {without.length > 0 && (
                <span className="text-red-700 dark:text-red-300">
                  {t("Number missing for {{names}}. Add it under Pay settings.", {
                    names: without.join(", "),
                  })}
                </span>
              )}
              <div className="mt-auto flex flex-wrap gap-2">
                <Button size="sm" variant="outline" onClick={() => save(kind)}>
                  {t("Download for Excel (CSV)")}
                </Button>
                {kind === "pf" && !without.length && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => download(`pf-ecr-${month}.txt`, ecr, true)}
                  >
                    {t("File for the PF website")}
                  </Button>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </Section>
  );
}
