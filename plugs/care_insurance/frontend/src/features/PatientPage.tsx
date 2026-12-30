import type { Claim, Page, PreAuth } from "../api/types";
import {
  LoadError,
  Loading,
  ManualNote,
  Nothing,
  PageFrame,
  Section,
  StatusBadge,
  TextLink,
} from "../components/Common";
import { Rows } from "../components/Worklist";
import { useInsurance, useInsuranceQuery, useT } from "../context";
import { formatDate } from "../lib/dates";
import { formatMoney } from "../lib/money";
import { ClaimForm } from "./ClaimForm";
import { Policies, usePolicies } from "./Policies";
import { PreAuthTable } from "./PreAuthsPage";

export function PatientPage({ patientId }: { patientId: string }) {
  const t = useT();
  const { facilityId, can } = useInsurance();
  const base = `/facility/${facilityId}/insurance`;
  const patient = encodeURIComponent(patientId);
  const policies = usePolicies(patientId);
  const claims = useInsuranceQuery<Page<Claim>>(
    `claim/?patient=${patient}&limit=200`,
  );
  const preauths = useInsuranceQuery<Page<PreAuth>>(
    `preauthorization/?patient=${patient}&limit=200`,
  );
  const active = (policies.data?.results ?? []).filter(
    (row) => row.status === "active",
  );
  const name = policies.data?.results[0]?.patient.name;
  return (
    <PageFrame
      title={
        name ? t("Insurance for {{name}}", { name }) : t("Patient's insurance")
      }
      back={{ to: base, label: t("Claims") }}
    >
      <ManualNote />
      <Policies patientId={patientId} />
      <Section
        title={t("Claims")}
        actions={
          can.write &&
          can.read_invoices &&
          active.length > 0 && (
            <ClaimForm patientId={patientId} policies={active} />
          )
        }
      >
        {claims.error ? (
          <LoadError error={claims.error} retry={() => claims.refetch()} />
        ) : !claims.data ? (
          <Loading />
        ) : claims.data.count === 0 ? (
          <Nothing
            title={t("No claims")}
            text={
              active.length
                ? t("Create one once the patient's invoice has been issued.")
                : t("Add an active policy first.")
            }
          />
        ) : (
          <Rows
            rows={claims.data.results}
            columns={[
              {
                label: t("Claim"),
                cell: (row) => (
                  <TextLink to={`${base}/claims/${row.id}`}>
                    <span className="whitespace-nowrap">{row.number}</span>
                  </TextLink>
                ),
              },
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
        )}
      </Section>
      <Section title={t("Pre-authorisations")}>
        {preauths.error ? (
          <LoadError error={preauths.error} retry={() => preauths.refetch()} />
        ) : !preauths.data ? (
          <Loading />
        ) : preauths.data.count === 0 ? (
          <Nothing
            title={t("No pre-authorisations")}
            text={t(
              "To request one, open the patient's encounter and choose the Insurance tab.",
            )}
          />
        ) : (
          <PreAuthTable rows={preauths.data.results} />
        )}
      </Section>
    </PageFrame>
  );
}
