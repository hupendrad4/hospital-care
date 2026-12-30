import { useCallback, useState } from "react";
import { withQuery } from "../api/client";
import type { Claim, Page, Payer, Summary } from "../api/types";
import {
  LoadError,
  Loading,
  ManualNote,
  Nothing,
  PageFrame,
  StatusBadge,
  TextLink,
} from "../components/Common";
import { FilterSelect, SearchBox } from "../components/Filters";
import { InsuranceNav } from "../components/InsuranceNav";
import { PAGE_SIZE, Pager, Rows } from "../components/Worklist";
import { useInsurance, useInsuranceQuery, useT } from "../context";
import { formatDate } from "../lib/dates";
import { label } from "../lib/labels";
import { formatMoney } from "../lib/money";

export function ClaimsPage() {
  const t = useT();
  const { facilityId } = useInsurance();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [payer, setPayer] = useState("");
  const [ageing, setAgeing] = useState("");
  const [offset, setOffset] = useState(0);

  // Any new filter starts again from the first page.
  const change = (set: (value: string) => void) => (value: string) => {
    set(value);
    setOffset(0);
  };
  const onSearch = useCallback((value: string) => {
    setSearch(value);
    setOffset(0);
  }, []);

  const summary = useInsuranceQuery<Summary>("claim/summary/");
  const payers = useInsuranceQuery<Page<Payer>>("payer/?limit=200");
  const claims = useInsuranceQuery<Page<Claim>>(
    withQuery("claim/", {
      search_text: search,
      status,
      payer,
      ageing,
      offset,
      limit: PAGE_SIZE,
    }),
  );

  return (
    <PageFrame title={t("Insurance")}>
      <InsuranceNav current="claims" />
      <ManualNote />
      {summary.data && (
        <section aria-labelledby="ageing-title" className="flex flex-col gap-2">
          <h3 id="ageing-title" className="text-sm font-medium">
            {t("Still owed by payers, by days since submission")}
          </h3>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {summary.data.ageing.map((row) => (
              <button
                key={row.bucket}
                type="button"
                aria-pressed={ageing === row.bucket}
                onClick={() =>
                  change(setAgeing)(ageing === row.bucket ? "" : row.bucket)
                }
                className="rounded-lg border bg-card p-3 text-left hover:bg-muted aria-pressed:border-primary"
              >
                <span className="block text-sm text-muted-foreground">
                  {t("{{range}} days", { range: row.bucket })}
                </span>
                <span className="block text-lg font-semibold tabular-nums">
                  {formatMoney(row.outstanding_amount)}
                </span>
                <span className="block text-sm text-muted-foreground tabular-nums">
                  {t("Claims: {{number}}", { number: row.count })}
                </span>
              </button>
            ))}
          </div>
        </section>
      )}
      <div className="flex flex-col gap-2 sm:flex-row">
        <SearchBox
          label={t("Search patient, member or payer reference")}
          onChange={onSearch}
        />
        <FilterSelect
          label={t("Status")}
          value={status}
          onChange={change(setStatus)}
          options={(summary.data?.statuses ?? []).map((row) => ({
            value: row.status,
            label: `${t(label(row.status))} (${row.count})`,
          }))}
        />
        <FilterSelect
          label={t("Payer")}
          value={payer}
          onChange={change(setPayer)}
          options={(payers.data?.results ?? [])
            .filter((row) => row.payer_type !== "tpa")
            .map((row) => ({ value: row.id, label: row.name }))}
        />
      </div>
      {claims.error ? (
        <LoadError error={claims.error} retry={() => claims.refetch()} />
      ) : !claims.data ? (
        <Loading />
      ) : claims.data.count === 0 ? (
        <Nothing
          title={t("No claims found")}
          text={t(
            "To start a claim, open the patient's page and choose Insurance.",
          )}
        />
      ) : (
        <>
          <Rows
            rows={claims.data.results}
            columns={[
              {
                label: t("Claim"),
                cell: (row) => (
                  <TextLink
                    to={`/facility/${facilityId}/insurance/claims/${row.id}`}
                  >
                    <span className="whitespace-nowrap">{row.number}</span>
                  </TextLink>
                ),
              },
              { label: t("Patient"), cell: (row) => row.patient.name },
              { label: t("Payer"), cell: (row) => row.payer.name },
              {
                label: t("Status"),
                cell: (row) => <StatusBadge status={row.status} />,
              },
              {
                label: t("Submitted"),
                cell: (row) => (
                  <span className="whitespace-nowrap">
                    {formatDate(row.submitted_on)}
                  </span>
                ),
              },
              {
                label: t("Days waiting"),
                cell: (row) => row.days_outstanding ?? "-",
                amount: true,
              },
              {
                label: t("Claimed"),
                cell: (row) => formatMoney(row.claimed_amount),
                amount: true,
              },
              {
                label: t("Still owed"),
                cell: (row) => formatMoney(row.outstanding_amount),
                amount: true,
              },
            ]}
          />
          <Pager
            count={claims.data.count}
            offset={offset}
            onChange={setOffset}
          />
        </>
      )}
    </PageFrame>
  );
}
