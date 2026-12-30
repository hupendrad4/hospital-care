import { Link } from "@tanstack/react-router";

import { Bars, Columns, Panel, Tile, Tiles } from "@/components/Charts";
import { linkButton } from "@/components/Common";
import { Days } from "@/components/Days";
import { useReports, useT } from "@/lib/reports";
import { money, points } from "@/lib/report";
import { cn } from "@/lib/utils";
import type { Amount, Summary } from "@/types";

export function MoneyReport({
  report,
  file,
}: {
  report: NonNullable<Summary["money"]>;
  file: string;
}) {
  const t = useT();
  const { facilityId } = useReports();
  const { totals, now, days } = report;
  const names: Record<string, string> = {
    cash: t("Cash"),
    ccca: t("Credit card"),
    cchk: t("Credit check"),
    cdac: t("Credit or debit account"),
    chck: t("Cheque"),
    ddpo: t("Direct deposit"),
    debc: t("Debit card"),
    patient: t("Patients"),
    insurer: t("Insurance companies"),
  };
  const named = (rows: Amount[]) =>
    rows.map((row) => ({
      name: row.name === null ? t("Other") : (names[row.name] ?? row.name),
      amount: row.amount,
    }));
  const exact = (value: number) => money(value, 2);
  return (
    <>
      <Tiles>
        <Tile
          label={t("Billed")}
          value={money(totals.billed)}
          note={t("Final bills only")}
        />
        <Tile
          label={t("Collected")}
          value={money(totals.collected)}
          note={
            totals.refunded > 0
              ? t("after {{amount}} given back", { amount: money(totals.refunded) })
              : undefined
          }
        />
        <Tile
          label={t("Unpaid now")}
          value={money(now.unpaid)}
          note={t("on {{number}} patient accounts", { number: now.unpaid_accounts })}
        />
        <Tile
          label={t("Not billed yet")}
          value={money(now.not_billed)}
          note={t("Charges waiting for a bill")}
        />
        {now.advance > 0 && (
          <Tile
            label={t("Paid in advance")}
            value={money(now.advance)}
            note={t("More paid than billed")}
          />
        )}
      </Tiles>
      <div className="grid gap-4 @4xl:grid-cols-[repeat(2,minmax(0,1fr))]">
        <Panel title={t("Billed and collected")} hint={t("In rupees")}>
          <Columns
            points={points(days, (d) => [d.billed, d.collected])}
            names={[t("Billed"), t("Collected")]}
            format={exact}
          />
        </Panel>
        <Panel title={t("What the bills were for")}>
          <Bars rows={named(report.services)} format={exact} />
        </Panel>
        <Panel title={t("How the money came in")}>
          <Bars rows={named(report.methods)} format={exact} />
        </Panel>
        <Panel title={t("Who paid")}>
          <Bars rows={named(report.sources)} format={exact} />
        </Panel>
        <Panel
          title={t("Largest unpaid bills")}
          hint={t("Not changed by the dates above")}
        >
          {now.most_owed.length ? (
            <ul className="divide-y text-sm">
              {now.most_owed.map((row) => (
                <li
                  key={row.account}
                  className="flex items-center justify-between gap-3 py-1"
                >
                  <Link
                    to={`/facility/${facilityId}/billing/account/${row.account}`}
                    className={cn(linkButton({ variant: "link", size: "sm" }), "px-0")}
                  >
                    {row.patient}
                  </Link>
                  <span className="font-medium tabular-nums">{exact(row.amount)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">{t("Nothing is unpaid")}</p>
          )}
        </Panel>
      </div>
      <Days
        file={`money-${file}`}
        days={days}
        columns={[
          { title: t("Billed"), read: (d) => d.billed },
          { title: t("Collected"), read: (d) => d.collected },
        ]}
        format={exact}
      />
    </>
  );
}
