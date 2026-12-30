import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, Section } from "@/components/Common";
import { Nothing, TextField } from "@/components/Form";
import { Button } from "@/components/ui/button";
import { bloodbankPath, request } from "@/lib/api";
import { COMPONENTS, download, REACTIONS } from "@/lib/blood";
import { useApi, useBloodbank, useT } from "@/lib/bloodbank";
import type { Report as ReportData } from "@/types";

export function Report() {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const [start, setStart] = useState(`${config.today.slice(0, 8)}01`);
  const [end, setEnd] = useState(config.today);
  const range = new URLSearchParams({ start, end });
  const report = useApi<ReportData>(bloodbankPath(facilityId, `report/?${range}`), {
    enabled: Boolean(start && end),
  });
  const file = useMutation({
    mutationFn: (kind: string) =>
      request<{ name: string; text: string }>(
        bloodbankPath(facilityId, `report/file/?${range}&kind=${kind}`),
      ),
    onSuccess: ({ name, text }) => download(name, text),
    onError: (error) => toast.error(error.message),
  });
  const columns: Record<string, string> = {
    received: t("Received"),
    issued: t("Given out"),
    emergency: t("Of these, emergency"),
    transfused: t("Used"),
    returned: t("Came back unused"),
    discarded: t("Discarded"),
  };
  const bank = config.permissions.manage || config.permissions.confirm;
  return (
    <>
      <div className="flex flex-wrap items-end gap-3">
        <div className="max-w-48 grow">
          <TextField text={t("From")} type="date" max={end} value={start} onChange={setStart} />
        </div>
        <div className="max-w-48 grow">
          <TextField text={t("To")} type="date" min={start} value={end} onChange={setEnd} />
        </div>
        {bank && (
          <>
            <Button variant="outline" disabled={file.isPending} onClick={() => file.mutate("issues")}>
              {t("Download bags given out")}
            </Button>
            <Button variant="outline" disabled={file.isPending} onClick={() => file.mutate("bags")}>
              {t("Download bags received")}
            </Button>
          </>
        )}
      </div>
      {bank && (
        <p className="text-sm text-muted-foreground">
          {t("The list of bags given out has patient names. Keep the file safe. It does not replace the registers the law requires.")}
        </p>
      )}
      {report.error ? (
        <ErrorState error={report.error} retry={() => void report.refetch()} />
      ) : !report.data ? (
        <Loading />
      ) : (
        <>
          <Section title={t("Bags")}>
            <div className="overflow-x-auto rounded-lg border bg-card">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b">
                    <th scope="col" className="p-2 text-left font-medium">
                      {t("Kind")}
                    </th>
                    {Object.entries(columns).map(([key, name]) => (
                      <th key={key} scope="col" className="p-2 text-right font-medium">
                        {name}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {report.data.components.map((row) => (
                    <tr key={row.component} className="border-b last:border-b-0">
                      <th scope="row" className="p-2 text-left font-medium">
                        {t(COMPONENTS[row.component])}
                      </th>
                      {Object.keys(columns).map((key) => (
                        <td key={key} className="p-2 text-right tabular-nums">
                          {row[key]}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Section>
          <Section title={t("Why bags were discarded")}>
            {report.data.discards.length ? (
              <ul className="divide-y rounded-lg border bg-card text-sm">
                {report.data.discards.map((row) => (
                  <li key={row.reason} className="flex justify-between gap-3 p-3">
                    <span className="[overflow-wrap:anywhere]">{row.reason}</span>
                    <b className="tabular-nums">{row.count}</b>
                  </li>
                ))}
              </ul>
            ) : (
              <Nothing>{t("No bags were discarded.")}</Nothing>
            )}
          </Section>
          <Section title={t("Reactions")}>
            {Object.keys(report.data.reactions).length ? (
              <ul className="divide-y rounded-lg border bg-card text-sm">
                {Object.entries(report.data.reactions).map(([kind, count]) => (
                  <li key={kind} className="flex justify-between gap-3 p-3">
                    <span>{t(REACTIONS[kind])}</span>
                    <b className="tabular-nums">{count}</b>
                  </li>
                ))}
              </ul>
            ) : (
              <Nothing>{t("No reactions were recorded.")}</Nothing>
            )}
          </Section>
        </>
      )}
    </>
  );
}
