import { useState } from "react";

import { ErrorState, Labelled, Loading, PageShell } from "@/components/Common";
import { HospitalReport } from "@/components/HospitalReport";
import { MoneyReport } from "@/components/MoneyReport";
import { StockReport } from "@/components/StockReport";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { reportsPath } from "@/lib/api";
import { toDateInput } from "@/lib/format";
import { useApi, useReports, useT } from "@/lib/reports";
import { shift } from "@/lib/report";
import type { Summary } from "@/types";

type Tab = "hospital" | "money" | "stock";

export function ReportsPage() {
  const t = useT();
  const { config } = useReports();
  const names: Record<Tab, string> = {
    hospital: t("Hospital"),
    money: t("Money"),
    stock: t("Stock"),
  };
  const tabs = (Object.keys(names) as Tab[]).filter(
    (name) => config.permissions[name],
  );
  const [tab, setTab] = useState<Tab>(tabs[0]);
  const [today] = useState(() => toDateInput(new Date()));
  const [dates, setDates] = useState({ first: shift(today, -6), last: today });
  return (
    <PageShell title={t("Reports")}>
      <div role="group" aria-label={t("Report")} className="flex flex-wrap gap-2">
        {tabs.map((name) => (
          <Button
            key={name}
            variant={tab === name ? "default" : "outline"}
            aria-pressed={tab === name}
            onClick={() => setTab(name)}
          >
            {names[name]}
          </Button>
        ))}
      </div>
      {tab === "stock" ? (
        <StockReport />
      ) : (
        <>
          <DateChoice today={today} dates={dates} onChange={setDates} />
          <SummaryReport tab={tab} dates={dates} />
        </>
      )}
    </PageShell>
  );
}

interface Dates {
  first: string;
  last: string;
}

function DateChoice({
  today,
  dates,
  onChange,
}: {
  today: string;
  dates: Dates;
  onChange: (dates: Dates) => void;
}) {
  const t = useT();
  const quick: [string, Dates][] = [
    [t("Today"), { first: today, last: today }],
    [t("Yesterday"), { first: shift(today, -1), last: shift(today, -1) }],
    [t("Last 7 days"), { first: shift(today, -6), last: today }],
    [t("Last 30 days"), { first: shift(today, -29), last: today }],
    [t("This month"), { first: `${today.slice(0, 8)}01`, last: today }],
    [t("Last 12 months"), { first: shift(today, -364), last: today }],
  ];
  return (
    <div className="flex flex-wrap items-end gap-2">
      {quick.map(([name, value]) => {
        const chosen = value.first === dates.first && value.last === dates.last;
        return (
          <Button
            key={name}
            size="sm"
            variant={chosen ? "secondary" : "ghost"}
            aria-pressed={chosen}
            onClick={() => onChange(value)}
          >
            {name}
          </Button>
        );
      })}
      <div className="flex gap-2">
        {(["first", "last"] as const).map((key) => (
          <Labelled key={key} text={key === "first" ? t("From") : t("To")}>
            {(id) => (
              <Input
                id={id}
                type="date"
                max={today}
                value={dates[key]}
                onChange={(event) => {
                  const day = event.target.value;
                  if (!day) return;
                  // Moving one end past the other takes the other with it.
                  const next = { ...dates, [key]: day };
                  if (next.first > next.last) next.first = next.last = day;
                  onChange(next);
                }}
              />
            )}
          </Labelled>
        ))}
      </div>
    </div>
  );
}

function SummaryReport({ tab, dates }: { tab: Tab; dates: Dates }) {
  const { facilityId } = useReports();
  const { first, last } = dates;
  const report = useApi<Summary>(
    reportsPath(facilityId, `summary/?${new URLSearchParams({ first, last })}`),
    // Someone may leave this open on a wall screen.
    { refetchInterval: 60_000 },
  );
  if (report.error)
    return <ErrorState error={report.error} retry={() => void report.refetch()} />;
  if (!report.data) return <Loading />;
  const { activity, beds, surgeries, money } = report.data;
  const file = first === last ? first : `${first}-to-${last}`;
  if (tab === "money") return money && <MoneyReport report={money} file={file} />;
  return (
    activity && (
      <HospitalReport
        activity={activity}
        beds={beds}
        surgeries={surgeries ?? true}
        file={file}
      />
    )
  );
}
