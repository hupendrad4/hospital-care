import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatDate } from "@/lib/format";
import { METHODS, money, monthName } from "@/lib/pay";
import { usePayroll, useT } from "@/lib/payroll";
import type { Direction, Slip, SlipLine } from "@/types";

/**
 * A page of its own. CARE prints only #section-to-print, placed at the corner of its
 * nearest positioned box, so nothing around it may be a dialog or a container.
 */
export function PayslipView({
  slip,
  month,
  onClose,
}: {
  slip: Slip;
  month: string;
  onClose: () => void;
}) {
  const t = useT();
  const { config } = usePayroll();
  const { days, legal } = slip;
  const named = (line: SlipLine) => (line.code ? t(line.name) : line.name);
  const lines = (direction: Direction) =>
    slip.lines.filter((line) => line.direction === direction);
  const facts: [string, string | number][] = [
    [t("Days in the month"), days.month],
    [t("Days on the payroll"), days.employed],
    [t("Paid leave days"), days.paid_leave],
    [t("Unpaid leave days"), days.unpaid_leave],
    [t("Absent shifts"), days.absent],
    [t("Half days"), days.half],
    ...(days.not_marked
      ? ([[t("Shifts not marked, paid as worked"), days.not_marked]] as [
          string,
          number,
        ][])
      : []),
    [t("Unpaid days"), days.unpaid],
  ];
  return (
    <div className="flex flex-col gap-4 py-4">
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={onClose}>
          {t("Go back")}
        </Button>
        {slip.id && (
          <Button onClick={() => window.print()}>{t("Print payslip")}</Button>
        )}
      </div>
      <div
        id="section-to-print"
        className="care-payslip flex max-w-3xl flex-col gap-4 rounded-lg border bg-card p-6 text-sm"
      >
        <div>
          <h1 className="text-xl leading-7 font-bold">
            {slip.hospital ?? config.hospital}
          </h1>
          {slip.address && <p className="whitespace-pre-line">{slip.address}</p>}
        </div>
        <div>
          <h2 className="text-lg leading-6 font-semibold">
            {t("Payslip for {{month}}", { month: monthName(month) })}
          </h2>
          <p>
            {slip.user.name} ({slip.user.username})
            {!!slip.jobs?.length && `, ${slip.jobs.join(", ")}`}
          </p>
          {!slip.id && (
            <Badge variant="yellow">{t("Draft. Not final, and can still change")}</Badge>
          )}
        </div>
        <dl className="grid grid-cols-[repeat(auto-fill,minmax(12rem,1fr))] gap-x-4 gap-y-1">
          {facts.map(([name, value]) => (
            <div key={name} className="flex justify-between gap-2 border-b py-1">
              <dt>{name}</dt>
              <dd className="font-medium">{value}</dd>
            </div>
          ))}
        </dl>
        <table className="w-full">
          <tbody>
            {slip.salary_parts.map((part) => (
              <Row
                key={part.first}
                name={t("Monthly salary {{amount}}, for {{days}} days", {
                  amount: money(part.amount),
                  days: part.days,
                })}
              />
            ))}
            <Row name={t("Salary for this month")} amount={slip.salary} />
            <Row name={t("Cut for unpaid days")} amount={slip.cut} minus />
            {lines("add").map((line, index) => (
              <Row
                key={`add-${index}`}
                name={line.percent ? `${named(line)} (${line.percent}%)` : named(line)}
                amount={line.amount}
              />
            ))}
            {lines("deduct").map((line, index) => (
              <Row
                key={`deduct-${index}`}
                name={line.percent ? `${named(line)} (${line.percent}%)` : named(line)}
                amount={line.amount}
                minus
              />
            ))}
            <tr className="border-t-2 text-base">
              <th scope="row" className="py-2 text-left font-semibold">
                {t("To pay")}
              </th>
              <td className="py-2 text-right font-semibold">{money(slip.net)}</td>
            </tr>
          </tbody>
        </table>
        {legal?.employer && (
          <p>
            {t("The hospital also pays {{amount}} for you to PF and ESI. This is not taken from your pay.", {
              amount: money(legal.employer.total),
            })}
          </p>
        )}
        {legal?.tax && Number(legal.tax.year_tax) > 0 && (
          <p>
            {legal.tax.fixed
              ? t("Income tax: a fixed amount from the accountant.")
              : t("Income tax: expected pay from April to March {{income}}, tax on it {{tax}}, taken before {{before}}. The rest is spread over {{months}} months.", {
                  income: money(legal.tax.income),
                  tax: money(legal.tax.year_tax),
                  before: money(legal.tax.before),
                  months: legal.tax.months_left,
                })}
          </p>
        )}
        <Formula />
        {slip.paid_on && (
          <p>
            {t("Paid on {{date}}, {{method}}", {
              date: formatDate(slip.paid_on),
              method: t(METHODS[slip.paid_method ?? "other"]),
            })}
          </p>
        )}
        {slip.finalised_at && (
          <p className="text-muted-foreground">
            {t("Made final on {{date}}", { date: formatDate(slip.finalised_at) })}
          </p>
        )}
      </div>
    </div>
  );
}

function Row({
  name,
  amount,
  minus,
}: {
  name: string;
  amount?: string;
  minus?: boolean;
}) {
  return (
    <tr className="border-b">
      <th scope="row" className="py-1.5 text-left font-normal">
        {name}
      </th>
      <td className="py-1.5 text-right whitespace-nowrap">
        {amount && (minus && Number(amount) ? `− ${money(amount)}` : money(amount))}
      </td>
    </tr>
  );
}

export function Formula() {
  const t = useT();
  return (
    <p className="text-muted-foreground">
      {t("How it is worked out: one day is the monthly salary divided by the calendar days in the month. Unpaid leave and an absent shift cost one day, a half day costs half. With two shifts on one day, each counts for half of it. Percentages are taken from the salary left after unpaid days. Fixed amounts are not cut.")}
    </p>
  );
}
