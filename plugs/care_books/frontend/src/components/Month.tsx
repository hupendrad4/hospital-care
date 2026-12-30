import { Download } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Bars, Columns, Panel, Tile, Tiles } from "@/components/Charts";
import { Choice, ErrorState, Labelled, Loading } from "@/components/Common";
import { Notice } from "@/components/Parts";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { booksPath, request } from "@/lib/api";
import { useApi, useBooks, useT } from "@/lib/books";
import {
  download,
  money,
  monthDates,
  monthTitle,
  points,
  recentMonths,
} from "@/lib/money";
import { SOURCES } from "@/lib/names";
import type { Export, Summary } from "@/types";

export function MonthChoice({
  month,
  onChange,
}: {
  month: string;
  onChange: (month: string) => void;
}) {
  const t = useT();
  const { today } = useBooks().config;
  return (
    <div className="max-w-72 min-w-48">
      <Labelled text={t("Month")}>
        {(id) => (
          <Choice
            id={id}
            value={month}
            onChange={(next) => next && onChange(next)}
            options={Object.fromEntries(
              recentMonths(today).map((name) => [name, monthTitle(name)]),
            )}
          />
        )}
      </Labelled>
    </div>
  );
}

export function Month() {
  const { facilityId, config } = useBooks();
  const [month, setMonth] = useState(config.today.slice(0, 7));
  const dates = monthDates(month, config.today);
  const report = useApi<Summary>(
    booksPath(facilityId, `summary/?${new URLSearchParams(dates)}`),
  );
  return (
    <>
      <MonthChoice month={month} onChange={setMonth} />
      {report.error ? (
        <ErrorState error={report.error} retry={() => void report.refetch()} />
      ) : report.data ? (
        <MonthReport report={report.data} />
      ) : (
        <Loading />
      )}
      <AccountantFile key={month} {...dates} />
    </>
  );
}

function MonthReport({ report }: { report: Summary }) {
  const t = useT();
  return (
    <>
      <Tiles>
        <Tile
          label={t("Money received")}
          value={money(report.income)}
          note={
            report.refunded > 0
              ? t("after {{amount}} given back", { amount: money(report.refunded) })
              : t("Same as Collected in Reports")
          }
        />
        <Tile
          label={t("Expenses paid")}
          value={money(report.expenses)}
          note={t("Bills not paid yet are not in this")}
        />
        <Tile
          label={t("Money left")}
          value={money(report.left)}
          note={t("Received less paid. This is not profit")}
        />
        <Tile
          label={t("Unpaid supplier bills, today")}
          value={money(report.unpaid)}
          note={
            report.overdue > 0
              ? t("{{amount}} is past its date", { amount: money(report.overdue) })
              : t("Nothing is past its date")
          }
        />
      </Tiles>
      {report.waiting > 0 && (
        <Notice>
          {t("Expenses waiting for approval: {{number}}", { number: report.waiting })}
        </Notice>
      )}
      {report.cash_difference !== 0 && (
        <Notice>
          {report.cash_difference < 0
            ? t("Cash counted this month was short by {{amount}} in total. See the cash book.", {
                amount: money(-report.cash_difference),
              })
            : t("Cash counted this month was over by {{amount}} in total. See the cash book.", {
                amount: money(report.cash_difference),
              })}
        </Notice>
      )}
      <div className="grid gap-4 @4xl:grid-cols-[repeat(2,minmax(0,1fr))]">
        <Panel title={t("Received and paid")} hint={t("In rupees")}>
          <Columns
            points={points(report.days, (d) => [d.income, d.expenses])}
            names={[t("Received"), t("Paid")]}
            format={money}
          />
        </Panel>
        <Panel title={t("What was paid for")}>
          <Bars rows={report.categories} format={money} />
        </Panel>
        <Panel title={t("Who paid us")}>
          <Bars
            rows={report.sources.map((row) => ({
              ...row,
              name: SOURCES[row.name] ? t(SOURCES[row.name]) : row.name,
            }))}
            format={money}
          />
        </Panel>
      </div>
    </>
  );
}

function AccountantFile({ first, last }: { first: string; last: string }) {
  const t = useT();
  const { facilityId, config } = useBooks();
  const [dates, setDates] = useState({ first, last });
  const [busy, setBusy] = useState(false);
  const get = async () => {
    setBusy(true);
    try {
      const found = await request<Export>(
        booksPath(facilityId, `summary/export/?${new URLSearchParams(dates)}`),
      );
      if (!found.rows) toast.info(t("Nothing recorded on these dates"));
      else download(found.file, found.csv);
    } catch (error) {
      toast.error((error as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Panel
      title={t("File for your accountant")}
      hint={t("Every receipt, bill and payment in one list that opens in Excel. It has no patient names.")}
    >
      <div className="flex flex-wrap items-end gap-3">
        {(["first", "last"] as const).map((key) => (
          <div key={key} className="max-w-56 min-w-40">
            <Labelled text={key === "first" ? t("From") : t("To")}>
              {(id) => (
                <Input
                  id={id}
                  type="date"
                  max={config.today}
                  value={dates[key]}
                  onChange={(event) => {
                    const value = event.target.value;
                    if (!value) return;
                    const next = { ...dates, [key]: value };
                    if (next.first > next.last) next.first = next.last = value;
                    setDates(next);
                  }}
                />
              )}
            </Labelled>
          </div>
        ))}
        <Button disabled={busy} onClick={() => void get()}>
          <Download aria-hidden />
          {t("Download")}
        </Button>
      </div>
    </Panel>
  );
}
