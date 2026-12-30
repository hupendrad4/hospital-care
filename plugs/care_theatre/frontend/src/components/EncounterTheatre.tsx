import { Link } from "@tanstack/react-router";

import { CaseRow } from "@/components/CaseRow";
import { ErrorState, linkButton, Loading, Section } from "@/components/Common";
import { theatrePath } from "@/lib/api";
import { useApi, useT, useTheatre } from "@/lib/theatre";
import type { CaseSummary, Page } from "@/types";

const CLOSED = ["completed", "cancelled", "entered_in_error", "discontinued"];

export function EncounterTheatre({
  encounter,
}: {
  encounter: { id: string; status: string };
}) {
  const t = useT();
  const { facilityId, config } = useTheatre();
  const cases = useApi<Page<CaseSummary>>(
    theatrePath(facilityId, `cases/?encounter=${encounter.id}&limit=200`),
  );
  return (
    <Section
      title={t("Surgery")}
      actions={
        config.permissions.write_case &&
        !CLOSED.includes(encounter.status) && (
          <Link
            to={`/facility/${facilityId}/theatre/new/${encounter.id}`}
            className={linkButton()}
          >
            {t("Request surgery")}
          </Link>
        )
      }
    >
      {cases.error ? (
        <ErrorState error={cases.error} retry={() => void cases.refetch()} />
      ) : !cases.data ? (
        <Loading />
      ) : cases.data.results.length ? (
        <ul className="divide-y rounded-md border">
          {cases.data.results.map((item) => (
            <CaseRow key={item.id} item={item} showDate />
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted-foreground">
          {t("No surgery has been requested in this encounter.")}
        </p>
      )}
    </Section>
  );
}
