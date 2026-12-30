import { useCallback, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { withQuery } from "../api/client";
import type { Page, PreAuth } from "../api/types";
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

const STATUSES = [
  "draft",
  "submitted",
  "queried",
  "approved",
  "partially_approved",
  "rejected",
  "cancelled",
];

export function PreAuthTable({ rows }: { rows: PreAuth[] }) {
  const t = useT();
  const { facilityId } = useInsurance();
  return (
    <Rows
      rows={rows}
      columns={[
        {
          label: t("Request"),
          cell: (row) => (
            <TextLink
              to={`/facility/${facilityId}/insurance/preauthorizations/${row.id}`}
            >
              {row.procedure || row.diagnosis}
            </TextLink>
          ),
        },
        { label: t("Patient"), cell: (row) => row.patient.name },
        { label: t("Payer"), cell: (row) => row.policy.payer.name },
        {
          label: t("Status"),
          cell: (row) => (
            <span className="inline-flex flex-wrap gap-1">
              <StatusBadge status={row.status} />
              {row.is_expired && (
                <Badge variant="destructive" size="sm">
                  {t("Expired")}
                </Badge>
              )}
              {row.parent && (
                <Badge variant="outline" size="sm">
                  {t("Enhancement")}
                </Badge>
              )}
            </span>
          ),
        },
        {
          label: t("Days waiting"),
          cell: (row) => row.days_waiting ?? "-",
          amount: true,
        },
        {
          label: t("Requested"),
          cell: (row) => formatMoney(row.requested_amount),
          amount: true,
        },
        {
          label: t("Approved"),
          cell: (row) => formatMoney(row.approved_amount),
          amount: true,
        },
        { label: t("Valid until"), cell: (row) => formatDate(row.valid_until) },
      ]}
    />
  );
}

export function PreAuthsPage() {
  const t = useT();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const onSearch = useCallback((value: string) => {
    setSearch(value);
    setOffset(0);
  }, []);
  const query = useInsuranceQuery<Page<PreAuth>>(
    withQuery("preauthorization/", {
      search_text: search,
      status,
      offset,
      limit: PAGE_SIZE,
      // Open requests show the longest wait first.
      ordering: ["submitted", "queried"].includes(status)
        ? "submitted_on"
        : "-created_date",
    }),
  );
  return (
    <PageFrame title={t("Insurance")}>
      <InsuranceNav current="preauthorizations" />
      <ManualNote />
      <div className="flex flex-col gap-2 sm:flex-row">
        <SearchBox
          label={t("Search patient, member or payer reference")}
          onChange={onSearch}
        />
        <FilterSelect
          label={t("Status")}
          value={status}
          onChange={(value) => {
            setStatus(value);
            setOffset(0);
          }}
          options={STATUSES.map((value) => ({ value, label: t(label(value)) }))}
        />
      </div>
      {query.error ? (
        <LoadError error={query.error} retry={() => query.refetch()} />
      ) : !query.data ? (
        <Loading />
      ) : query.data.count === 0 ? (
        <Nothing
          title={t("No pre-authorisations found")}
          text={t(
            "To request one, open the patient's encounter and choose the Insurance tab.",
          )}
        />
      ) : (
        <>
          <PreAuthTable rows={query.data.results} />
          <Pager
            count={query.data.count}
            offset={offset}
            onChange={setOffset}
          />
        </>
      )}
    </PageFrame>
  );
}
