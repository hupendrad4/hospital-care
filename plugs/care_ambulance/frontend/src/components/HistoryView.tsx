import { useState } from "react";
import { toast } from "sonner";

import { ErrorState, Labelled, Loading } from "@/components/Common";
import { TripDialog } from "@/components/TripDialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAmbulance, useApi, useT } from "@/lib/ambulance";
import { ambulancePath, download } from "@/lib/api";
import { formatDateTime, shiftDay } from "@/lib/format";
import { BILL, duration, money, STATUS, TRIP_KIND } from "@/lib/trips";
import type { History } from "@/types";

export function HistoryView() {
  const t = useT();
  const { facilityId, config } = useAmbulance();
  const [first, setFirst] = useState(shiftDay(config.today, -29));
  const [last, setLast] = useState(config.today);
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState("");
  const [saving, setSaving] = useState(false);
  const ordered = Boolean(first && last) && first <= last;
  const params = new URLSearchParams({ first, last });
  const history = useApi<History>(
    ambulancePath(facilityId, `history/?${params}&offset=${offset}`),
    { enabled: ordered },
  );
  const save = async () => {
    setSaving(true);
    try {
      await download(
        ambulancePath(facilityId, `history/export/?${params}`),
        `ambulance-${first}-to-${last}.csv`,
      );
    } catch (error) {
      toast.error((error as Error).message);
    }
    setSaving(false);
  };
  const day = (text: string, value: string, set: (value: string) => void) => (
    <div className="max-w-52 min-w-40 grow">
      <Labelled text={text}>
        {(id) => (
          <Input
            id={id}
            type="date"
            value={value}
            onChange={(event) => {
              set(event.target.value);
              setOffset(0);
            }}
          />
        )}
      </Labelled>
    </div>
  );
  return (
    <>
      <div className="flex flex-wrap items-end gap-3">
        {day(t("From day"), first, setFirst)}
        {day(t("To day"), last, setLast)}
        <Button
          variant="outline"
          disabled={!ordered || saving || !history.data?.totals.count}
          onClick={() => void save()}
        >
          {t("Download for Excel (CSV)")}
        </Button>
      </div>
      {!ordered ? (
        <p className="text-sm">{t("Choose a first day that is not after the last.")}</p>
      ) : history.error ? (
        <ErrorState error={history.error} retry={() => void history.refetch()} />
      ) : !history.data ? (
        <Loading />
      ) : (
        <>
          <Totals totals={history.data.totals} />
          {history.data.results.length === 0 ? (
            <p className="rounded-md border p-4 text-sm text-muted-foreground">
              {t("No trips ended in these days.")}
            </p>
          ) : (
            <div className="overflow-x-auto rounded-lg border bg-card">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b text-left">
                    {[
                      t("Wanted"),
                      t("Trip"),
                      t("Patient or caller"),
                      t("Vehicle and driver"),
                      t("Call to patient"),
                      t("Km"),
                      t("Amount"),
                      t("Details"),
                    ].map((text) => (
                      <th key={text} scope="col" className="p-2 font-medium">
                        {text}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {history.data.results.map((trip) => (
                    <tr key={trip.id} className="border-b align-top last:border-b-0">
                      <td className="p-2 whitespace-nowrap">
                        {formatDateTime(trip.wanted_at)}
                      </td>
                      <td className="p-2">
                        {t(TRIP_KIND[trip.kind])}
                        <span className="block text-muted-foreground">
                          {trip.pickup} → {trip.drop}
                        </span>
                        {trip.status === "cancelled" && (
                          <b>
                            {t(STATUS.cancelled)}: {trip.cancel_reason}
                          </b>
                        )}
                      </td>
                      <td className="p-2">{trip.patient_name || trip.caller_name}</td>
                      <td className="p-2">
                        {trip.vehicle?.registration}
                        <span className="block text-muted-foreground">
                          {trip.driver?.name}
                        </span>
                      </td>
                      <td className="p-2">
                        {trip.response_minutes === null
                          ? "–"
                          : duration(trip.response_minutes)}
                      </td>
                      <td className="p-2">{trip.km ?? "–"}</td>
                      <td className="p-2">
                        {trip.money.state === null
                          ? "–"
                          : trip.money.amount === null
                            ? t("No price set")
                            : money(trip.money.amount)}
                        {trip.money.state && (
                          <span className="block text-muted-foreground">
                            {t(BILL[trip.money.state])}
                          </span>
                        )}
                      </td>
                      <td className="p-2">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setOpen(trip.id)}
                        >
                          {t("Open")}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {history.data.totals.count > history.data.page && (
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <Button
                size="sm"
                variant="outline"
                disabled={!offset}
                onClick={() => setOffset(Math.max(0, offset - history.data.page))}
              >
                {t("Newer trips")}
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={offset + history.data.page >= history.data.totals.count}
                onClick={() => setOffset(offset + history.data.page)}
              >
                {t("Older trips")}
              </Button>
              {t("{{first}} to {{last}} of {{total}}", {
                first: offset + 1,
                last: offset + history.data.results.length,
                total: history.data.totals.count,
              })}
            </div>
          )}
        </>
      )}
      {open && <TripDialog id={open} onClose={() => setOpen("")} />}
    </>
  );
}

function Totals({ totals }: { totals: History["totals"] }) {
  const t = useT();
  const boxes = [
    [t("Finished trips"), totals.finished],
    [t("Cancelled"), totals.cancelled],
    [t("Distance"), `${totals.km} km`],
    [
      t("Average time from call to patient"),
      totals.response_minutes === null ? "–" : duration(totals.response_minutes),
    ],
    [t("On patients' bills"), money(totals.on_bill)],
    [t("Not on the bill yet"), money(totals.not_on_bill)],
    [t("To collect"), money(totals.to_collect)],
  ] as const;
  return (
    <div>
      <dl className="grid grid-cols-[repeat(auto-fill,minmax(10rem,1fr))] gap-3">
        {boxes.map(([text, value]) => (
          <div key={text} className="flex flex-col rounded-lg border bg-card p-3">
            <dt className="text-sm text-muted-foreground">{text}</dt>
            <dd className="hm-figure text-xl">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 text-sm text-muted-foreground">
        {t("“To collect” is what trips without a visit cost. It does not say whether someone paid.")}{" "}
        {t("The average leaves out trips booked for later.")}
        {totals.no_price > 0 &&
          ` ${t("Trips without a price, not counted in the amounts: {{number}}.", { number: totals.no_price })}`}
      </p>
    </div>
  );
}
