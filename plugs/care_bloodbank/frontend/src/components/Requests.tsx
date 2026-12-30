import { Link } from "@tanstack/react-router";

import { ErrorState, Loading, Section } from "@/components/Common";
import { Nothing } from "@/components/Form";
import { Badge } from "@/components/ui/badge";
import { bloodbankPath } from "@/lib/api";
import { COMPONENTS, URGENCY } from "@/lib/blood";
import { useApi, useBloodbank, useT } from "@/lib/bloodbank";
import { formatDateTime } from "@/lib/format";
import type { BloodRequest } from "@/types";

export function RequestLine({ row, showPatient = true }: { row: BloodRequest; showPatient?: boolean }) {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const bank = config.permissions.manage || config.permissions.confirm;
  const urgency = URGENCY[row.urgency];
  // Compared with the server's clock: a wrong clock on this computer must not matter.
  const late = row.status === "open" && Date.parse(row.needed_by) < Date.parse(config.now);
  const title = `${t(COMPONENTS[row.component])} × ${row.units}`;
  return (
    <li className="flex flex-wrap items-center gap-3 p-3 text-sm">
      <span className="min-w-48 grow">
        {bank ? (
          <Link
            to={`/facility/${facilityId}/blood-bank/requests/${row.id}`}
            className="font-semibold text-blue-700 underline underline-offset-4 dark:text-blue-300"
          >
            {title}
          </Link>
        ) : (
          <b>{title}</b>
        )}
        <span className="block">
          {showPatient && [row.patient.name, row.place].filter(Boolean).join(", ")}
        </span>
        <span className="block text-muted-foreground">
          {t("Ordered by {{name}}", { name: row.doctor })} · {row.reason}
        </span>
        {row.cancel_reason && (
          <span className="block text-muted-foreground">
            {t("Cancelled: {{reason}}", { reason: row.cancel_reason })}
          </span>
        )}
      </span>
      <span className="text-muted-foreground">
        {t("Needed by {{time}}", { time: formatDateTime(row.needed_by) })}
        <span className="block">
          {t("{{given}} of {{units}} given out, {{kept}} kept", {
            given: row.given,
            units: row.units,
            kept: row.kept,
          })}
        </span>
      </span>
      {row.status === "open" ? (
        <>
          <Badge variant={urgency.variant}>{t(urgency.name)}</Badge>
          {late && <Badge variant="danger">{t("Late")}</Badge>}
        </>
      ) : (
        <Badge variant="neutral">
          {row.status === "done" ? t("Complete") : t("Cancelled")}
        </Badge>
      )}
    </li>
  );
}

export function Requests() {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const list = useApi<{ waiting: BloodRequest[]; recent: BloodRequest[] }>(
    bloodbankPath(facilityId, "requests/"),
    { refetchInterval: 30_000 },
  );
  if (list.error)
    return <ErrorState error={list.error} retry={() => void list.refetch()} />;
  if (!list.data) return <Loading />;
  const order = ["emergency", "urgent", "routine"];
  const waiting = [...list.data.waiting].sort(
    (a, b) => order.indexOf(a.urgency) - order.indexOf(b.urgency),
  );
  return (
    <>
      <Section title={t("Waiting for blood")}>
        {!(config.permissions.manage || config.permissions.confirm) && (
          <p className="text-sm text-muted-foreground">
            {t("Your own requests. To ask for blood, open the patient's visit and choose Blood.")}
          </p>
        )}
        {waiting.length ? (
          <ul className="divide-y rounded-lg border bg-card">
            {waiting.map((row) => (
              <RequestLine key={row.id} row={row} />
            ))}
          </ul>
        ) : (
          <Nothing>{t("Nobody is waiting for blood.")}</Nothing>
        )}
      </Section>
      {list.data.recent.length > 0 && (
        <Section title={t("Finished in the last 30 days")}>
          <ul className="divide-y rounded-lg border bg-card">
            {list.data.recent.map((row) => (
              <RequestLine key={row.id} row={row} />
            ))}
          </ul>
        </Section>
      )}
    </>
  );
}
