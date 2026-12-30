import { useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, Section } from "@/components/Common";
import { Nothing } from "@/components/Form";
import { IssueCard } from "@/components/IssueCard";
import { PatientBlood } from "@/components/PatientBlood";
import { ReasonDialog } from "@/components/ReasonDialog";
import { RequestDialog } from "@/components/RequestDialog";
import { RequestLine } from "@/components/Requests";
import { Button } from "@/components/ui/button";
import { bloodbankPath } from "@/lib/api";
import { useApi, useBloodbank, useT, useWrite } from "@/lib/bloodbank";
import type { Visit } from "@/types";

const CLOSED = ["completed", "cancelled", "entered_in_error", "discontinued", "discharged"];

/** Everything about blood for one patient, on their visit. */
export function EncounterBlood({ encounter }: { encounter: { id: string; status: string } }) {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const [asking, setAsking] = useState(false);
  const visit = useApi<Visit>(bloodbankPath(facilityId, `visits/${encounter.id}/`), {
    refetchInterval: 30_000,
  });
  const cancel = useWrite(
    ({ id, reason }: { id: string; reason: string }) => ({
      path: `requests/${id}/cancel/`,
      body: { reason },
    }),
    () => toast.success(t("Request cancelled")),
  );
  if (visit.error)
    return <ErrorState error={visit.error} retry={() => void visit.refetch()} />;
  if (!visit.data) return <Loading />;
  const { blood, requests, issues } = visit.data;
  const closed = CLOSED.includes(encounter.status);
  const may = config.permissions.request && !closed;
  return (
    <div className="@container flex flex-col gap-6">
      <Section title={t("Bags for this patient")}>
        {issues.length ? (
          <ul className="flex flex-col gap-3">
            {issues.map((issue) => (
              <IssueCard key={issue.id} issue={issue} bedside />
            ))}
          </ul>
        ) : (
          <Nothing>{t("No blood has been given out for this patient in this hospital.")}</Nothing>
        )}
      </Section>
      <Section
        title={t("Requests in this visit")}
        actions={may && <Button onClick={() => setAsking(true)}>{t("Ask for blood")}</Button>}
      >
        {requests.length ? (
          <div className="flex flex-col gap-2">
            {requests.map((row) => (
              <ul key={row.id} className="rounded-lg border bg-card">
                <RequestLine row={row} showPatient={false} />
                {row.status === "open" && may && (
                  <li className="px-3 pb-3">
                    <ReasonDialog
                      action={t("Cancel request")}
                      size="sm"
                      destructive
                      pending={cancel.isPending}
                      onConfirm={(reason) => cancel.mutate({ id: row.id, reason })}
                    />
                  </li>
                )}
              </ul>
            ))}
          </div>
        ) : (
          <Nothing>{t("No blood has been asked for in this visit.")}</Nothing>
        )}
      </Section>
      <PatientBlood blood={blood} encounter={encounter.id} closed={closed} />
      {asking && <RequestDialog encounter={encounter.id} onClose={() => setAsking(false)} />}
    </div>
  );
}
