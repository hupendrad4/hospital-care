import { Columns, Meter, Panel, Tile, Tiles } from "@/components/Charts";
import { Days } from "@/components/Days";
import { useT } from "@/lib/reports";
import { points } from "@/lib/report";
import type { Summary } from "@/types";

type Day = NonNullable<Summary["activity"]>["days"][number];

export function HospitalReport({
  activity,
  beds,
  surgeries,
  file,
}: {
  activity: NonNullable<Summary["activity"]>;
  beds: Summary["beds"];
  surgeries: boolean;
  file: string;
}) {
  const t = useT();
  const { totals, days } = activity;
  const number = (value: number) => String(value);
  const share = beds?.total ? Math.round((beds.occupied / beds.total) * 100) : 0;
  const known = days.filter((day) => day.patients_in_beds !== null);
  return (
    <>
      <Tiles>
        {beds && (
          <>
        <Tile
          label={t("Beds in use now")}
          value={`${share}%`}
          note={t("{{used}} of {{total}} beds", {
            used: beds.occupied,
            total: beds.total,
          })}
        />
        <Tile label={t("Admissions")} value={totals.admissions} />
        <Tile
          label={t("Discharges")}
          value={totals.discharges}
          note={
            totals.deaths > 0
              ? t("including {{number}} deaths", { number: totals.deaths })
              : undefined
          }
        />
        <Tile
          label={t("Average stay")}
          value={
            totals.average_stay_days === null
              ? "–"
              : totals.average_stay_days < 1
                ? t("Under a day")
                : t("{{number}} days", { number: totals.average_stay_days })
          }
          note={t("of patients who left")}
        />
          </>
        )}
        <Tile label={t("Outpatient visits")} value={totals.outpatients} />
        <Tile label={t("Emergency visits")} value={totals.emergencies} />
        {surgeries && (
          <Tile label={t("Surgeries done")} value={totals.surgeries} />
        )}
      </Tiles>
      <div className="grid gap-4 @4xl:grid-cols-[repeat(2,minmax(0,1fr))]">
        {beds && (
          <>
        <Panel title={t("Admissions and discharges")}>
          <Columns
            points={points(days, (d) => [d.admissions, d.discharges])}
            names={[t("Admissions"), t("Discharges")]}
            format={number}
          />
        </Panel>
        <Panel
          title={t("Beds in use now, by category")}
          hint={t("Not changed by the dates above")}
        >
          <ul className="flex flex-col gap-3">
            {beds.categories.map((row) => (
              <Meter
                key={row.name ?? ""}
                name={row.name ?? t("No category")}
                value={row.occupied}
                total={row.total}
                note={[
                  t("{{number}} free", { number: row.free }),
                  row.reserved && t("{{number}} booked", { number: row.reserved }),
                  row.cleaning && t("{{number}} cleaning", { number: row.cleaning }),
                  row.out_of_use &&
                    t("{{number}} out of use", { number: row.out_of_use }),
                ]
                  .filter(Boolean)
                  .join(" · ")}
              />
            ))}
          </ul>
        </Panel>
          </>
        )}
        {beds && known.length > 1 && known.length <= 31 && (
          <Panel
            title={t("Patients in beds")}
            hint={t("At midnight each day, and now for today")}
          >
            <Columns
              points={points(known, (d) => [d.patients_in_beds ?? 0])}
              names={[t("Patients in beds")]}
              format={number}
            />
          </Panel>
        )}
        <Panel title={t("Outpatient and emergency visits")}>
          <Columns
            points={points(days, (d) => [d.outpatients, d.emergencies])}
            names={[t("Outpatient"), t("Emergency")]}
            format={number}
          />
        </Panel>
      </div>
      <Days
        file={`hospital-${file}`}
        days={days}
        columns={[
          ...(beds
            ? [
          { title: t("Admissions"), read: (d: Day) => d.admissions },
          { title: t("Discharges"), read: (d: Day) => d.discharges },
          { title: t("Patients in beds"), read: (d: Day) => d.patients_in_beds },
              ]
            : []),
          { title: t("Outpatient"), read: (d) => d.outpatients },
          { title: t("Emergency"), read: (d) => d.emergencies },
          ...(surgeries
            ? [{ title: t("Surgeries"), read: (d: Day) => d.surgeries }]
            : []),
        ]}
      />
    </>
  );
}
