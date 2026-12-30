import { ArrowRight } from "lucide-react";
import type { ReactNode } from "react";

import { Columns, Meter, Panel } from "@/components/Charts";
import { ErrorState, Loading } from "@/components/Common";
import { reportsPath } from "@/lib/api";
import { formatTime, toDateInput } from "@/lib/format";
import { headline, money, points, shift } from "@/lib/report";
import { ReportsProvider, useApi, useReports, useT } from "@/lib/reports";
import type { Summary } from "@/types";

/** The hospital at a glance, on CARE's first page. Only for people who may see reports. */
export function HospitalToday({
  facilityId,
  permissions,
}: {
  facilityId: string;
  permissions: string[];
}) {
  const may = ["can_view_hospital_report", "can_view_money_report"];
  if (!may.some((name) => permissions.includes(name))) return null;
  return (
    <ReportsProvider facilityId={facilityId}>
      <Today />
    </ReportsProvider>
  );
}

function Today() {
  const t = useT();
  const { facilityId } = useReports();
  const today = toDateInput(new Date());
  const dates = new URLSearchParams({ first: shift(today, -6), last: today });
  const report = useApi<Summary>(reportsPath(facilityId, `summary/?${dates}`), {
    // Someone may leave this open on a wall screen.
    refetchInterval: 60_000,
  });
  if (report.error)
    return (
      <ErrorState error={report.error} retry={() => void report.refetch()} />
    );
  if (!report.data) return <Loading />;
  const { activity, beds, surgeries, money: paid } = report.data;
  const now = activity?.days.at(-1);
  const taken = paid?.days.at(-1);
  const finding = headline(beds, taken?.collected, now?.outpatients);
  const number = (value: number) => String(value);
  return (
    <section
      aria-label={t("Hospital today")}
      className="@container flex flex-col gap-5"
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-3xl leading-10">
            {t(finding.text, finding.values)}
          </h2>
          <p className="text-sm text-muted-foreground">
            {now &&
              beds &&
              `${t("{{in}} admitted and {{out}} discharged so far today.", {
                in: now.admissions,
                out: now.discharges,
              })} `}
            {t("As of {{time}}.", {
              time: formatTime(new Date(report.dataUpdatedAt)),
            })}
          </p>
        </div>
        <a
          href={`/facility/${facilityId}/reports`}
          className="inline-flex items-center gap-1 text-sm font-semibold text-primary underline-offset-4 hover:underline"
        >
          {t("Open reports")}
          <ArrowRight aria-hidden className="size-4" />
        </a>
      </div>
      {/* Each figure has a line on its left; the one at the edge is cut off. */}
      <div className="overflow-x-clip border-y py-3">
        <dl className="-ml-3 grid grid-cols-[repeat(auto-fit,minmax(7.25rem,1fr))] gap-y-4">
          {beds && (
            <Figure
              label={t("Beds in use")}
              value={`${beds.occupied}`}
              note={t("of {{total}}", { total: beds.total })}
            />
          )}
          {now && (
            <>
              {beds && (
                <>
                  <Figure
                    label={t("Admitted")}
                    value={now.admissions}
                    note={t("today")}
                  />
                  <Figure
                    label={t("Discharged")}
                    value={now.discharges}
                    note={t("today")}
                  />
                </>
              )}
              <Figure
                label={t("Outpatients")}
                value={now.outpatients}
                note={t("today")}
              />
              <Figure
                label={t("Emergencies")}
                value={now.emergencies}
                note={t("today")}
              />
              {surgeries && (
                <Figure
                  label={t("Surgeries")}
                  value={now.surgeries}
                  note={t("today")}
                />
              )}
            </>
          )}
          {taken && (
            <Figure
              label={t("Collected")}
              value={money(taken.collected)}
              note={t("today")}
            />
          )}
          {paid && (
            <Figure
              label={t("Unpaid")}
              value={money(paid.now.unpaid)}
              note={t("{{number}} accounts", {
                number: paid.now.unpaid_accounts,
              })}
            />
          )}
        </dl>
      </div>
      <div className="grid gap-4 @4xl:grid-cols-[repeat(2,minmax(0,1fr))]">
        {beds && (
          <Panel
            title={t("Where the beds are")}
            hint={t("Beds in use now, by category")}
          >
            <ul className="flex flex-col gap-3">
              {beds.categories.map((row) => (
                <Meter
                  key={row.name ?? ""}
                  name={row.name ?? t("No category")}
                  value={row.occupied}
                  total={row.total}
                  note={t("{{number}} free", { number: row.free })}
                />
              ))}
            </ul>
          </Panel>
        )}
        {activity && beds && (
          <Panel title={t("Who came and who left")} hint={t("Last 7 days")}>
            <Columns
              points={points(activity.days, (d) => [
                d.admissions,
                d.discharges,
              ])}
              names={[t("Admissions"), t("Discharges")]}
              format={number}
            />
          </Panel>
        )}
        {activity && !beds && (
          <Panel title={t("Outpatient visits")} hint={t("Last 7 days")}>
            <Columns
              points={points(activity.days, (d) => [d.outpatients])}
              names={[t("Outpatient visits")]}
              format={number}
            />
          </Panel>
        )}
        {paid && (!activity || !beds) && (
          <Panel title={t("Billed and collected")} hint={t("Last 7 days")}>
            <Columns
              points={points(paid.days, (d) => [d.billed, d.collected])}
              names={[t("Billed"), t("Collected")]}
              format={(value) => money(value)}
            />
          </Panel>
        )}
      </div>
    </section>
  );
}

function Figure({
  label,
  value,
  note,
}: {
  label: string;
  value: ReactNode;
  note: string;
}) {
  return (
    <div className="border-l px-3">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="hm-figure text-2xl leading-8">{value}</dd>
      <dd className="text-xs text-muted-foreground">{note}</dd>
    </div>
  );
}
