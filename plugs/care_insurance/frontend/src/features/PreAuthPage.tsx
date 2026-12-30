import { AlertTriangle } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import type { Page, Policy, PreAuth } from "../api/types";
import { ActionDialog, type FieldSpec } from "../components/ActionDialog";
import {
  Facts,
  History,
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
import {
  useInsurance,
  useInsuranceMutation,
  useInsuranceQuery,
  useT,
} from "../context";
import { formatDate, todayInput } from "../lib/dates";
import { formatMoney } from "../lib/money";
import { Policies, usePolicies } from "./Policies";
import { PreAuthTable } from "./PreAuthsPage";
import { SendMessage } from "./SendMessage";
import { NoteAction, SubmitAction } from "./shared";

function PreAuthForm({
  encounterId,
  policies = [],
  preauth,
}: {
  encounterId?: string;
  policies?: Policy[];
  preauth?: PreAuth;
}) {
  const t = useT();
  const save = useInsuranceMutation(
    preauth ? `preauthorization/${preauth.id}/` : "preauthorization/",
  );
  const fields: FieldSpec[] = [
    ...(preauth
      ? []
      : [
          {
            name: "policy",
            label: t("Policy"),
            type: "select" as const,
            required: true,
            options: policies.map((row) => ({
              value: row.id,
              label: `${row.payer.name}, ${row.member_number}`,
            })),
          },
        ]),
    {
      name: "diagnosis",
      label: t("Diagnosis"),
      type: "textarea",
      required: true,
    },
    { name: "procedure", label: t("Planned procedure") },
    {
      name: "requested_amount",
      label: t("Requested amount"),
      type: "money",
      required: true,
    },
    { name: "note", label: t("Note"), type: "textarea" },
  ];
  return (
    <ActionDialog
      trigger={preauth ? t("Edit draft") : t("New pre-authorisation")}
      title={preauth ? t("Edit draft") : t("New pre-authorisation")}
      submitLabel={preauth ? t("Save draft") : t("Create draft")}
      fields={fields}
      initial={
        preauth
          ? {
              diagnosis: preauth.diagnosis,
              procedure: preauth.procedure ?? "",
              requested_amount: preauth.requested_amount,
              note: preauth.note ?? "",
            }
          : { policy: policies[0]?.id ?? "" }
      }
      onSubmit={(values) =>
        save.mutateAsync({
          method: preauth ? "PATCH" : "POST",
          body: {
            ...(!preauth && { policy: values.policy, encounter: encounterId }),
            diagnosis: values.diagnosis,
            procedure: values.procedure?.trim() || null,
            requested_amount: values.requested_amount.trim(),
            note: values.note?.trim() || null,
          },
        })
      }
    />
  );
}

function Actions({ preauth }: { preauth: PreAuth }) {
  const t = useT();
  const { can } = useInsurance();
  const path = `preauthorization/${preauth.id}/`;
  const approve = useInsuranceMutation(`${path}approve/`);
  const enhance = useInsuranceMutation(`${path}enhance/`);
  const is = (...statuses: string[]) => statuses.includes(preauth.status);
  return (
    <>
      {can.write && is("draft", "submitted", "queried") && (
        <SendMessage preauthId={preauth.id} />
      )}
      {can.write && is("draft") && (
        <>
          <PreAuthForm preauth={preauth} />
          <SubmitAction path={path} />
        </>
      )}
      {can.decide && is("submitted") && (
        <NoteAction
          path={`${path}query/`}
          title={t("Record payer's query")}
          field="note"
          label={t("What did the payer ask?")}
        />
      )}
      {can.write && is("queried") && (
        <NoteAction
          path={`${path}respond/`}
          title={t("Record our reply")}
          field="note"
          label={t("What was sent to the payer?")}
        />
      )}
      {can.decide && is("submitted", "queried") && (
        <>
          <NoteAction
            path={`${path}reject/`}
            title={t("Record rejection")}
            field="reason"
            label={t("Payer's reason")}
            destructive
          />
          <ActionDialog
            trigger={t("Record approval")}
            title={t("Record approval")}
            submitLabel={t("Record approval")}
            variant="primary"
            fields={[
              {
                name: "approved_amount",
                label: t("Approved amount"),
                type: "money",
                required: true,
                hint: t("Requested {{amount}}", {
                  amount: formatMoney(preauth.requested_amount),
                }),
              },
              {
                name: "valid_until",
                label: t("Valid until"),
                type: "date",
                required: true,
                min: todayInput(),
              },
              { name: "reference", label: t("Payer's approval number") },
              { name: "note", label: t("Note"), type: "textarea" },
            ]}
            initial={{ approved_amount: preauth.requested_amount }}
            onSubmit={(values) =>
              approve.mutateAsync({
                body: {
                  approved_amount: values.approved_amount.trim(),
                  valid_until: values.valid_until,
                  reference: values.reference?.trim() || null,
                  note: values.note?.trim() || null,
                },
              })
            }
          />
        </>
      )}
      {can.write && !preauth.parent && is("approved", "partially_approved") && (
        <ActionDialog
          trigger={t("Request more")}
          title={t("Request an enhancement")}
          description={t(
            "Ask the payer for more than was approved, for example after a longer stay. This creates a separate draft.",
          )}
          submitLabel={t("Create draft")}
          fields={[
            {
              name: "requested_amount",
              label: t("Additional amount"),
              type: "money",
              required: true,
            },
            {
              name: "note",
              label: t("Reason"),
              type: "textarea",
              required: true,
            },
          ]}
          onSubmit={(values) =>
            enhance.mutateAsync({
              body: {
                requested_amount: values.requested_amount.trim(),
                note: values.note,
              },
            })
          }
        />
      )}
      {can.write && !is("rejected", "cancelled") && (
        <NoteAction
          path={`${path}cancel/`}
          title={t("Cancel request")}
          field="reason"
          label={t("Reason")}
          destructive
        />
      )}
    </>
  );
}

export function PreAuthPage({ preauthId }: { preauthId: string }) {
  const t = useT();
  const { facilityId } = useInsurance();
  const base = `/facility/${facilityId}/insurance`;
  const query = useInsuranceQuery<PreAuth>(
    `preauthorization/${encodeURIComponent(preauthId)}/`,
  );
  if (query.error)
    return <LoadError error={query.error} retry={() => query.refetch()} />;
  const preauth = query.data;
  if (!preauth) return <Loading />;
  return (
    <PageFrame
      title={preauth.parent ? t("Enhancement request") : t("Pre-authorisation")}
      badge={<StatusBadge status={preauth.status} />}
      back={{
        to: `${base}/preauthorizations`,
        label: t("Pre-authorisations"),
      }}
      actions={<Actions preauth={preauth} />}
    >
      <ManualNote />
      {preauth.exceeds_sum_insured && (
        <Alert variant="warning">
          <AlertTriangle />
          <AlertDescription>
            {t("The amount requested is above the policy's sum insured.")}
          </AlertDescription>
        </Alert>
      )}
      {preauth.is_expired && (
        <Alert variant="warning">
          <AlertTriangle />
          <AlertDescription>{t("This approval has expired.")}</AlertDescription>
        </Alert>
      )}
      <Facts
        items={[
          [
            t("Patient"),
            <TextLink
              key="patient"
              to={`${base}/patients/${preauth.patient.id}`}
            >
              {preauth.patient.name}
            </TextLink>,
          ],
          [t("Payer"), preauth.policy.payer.name],
          [t("TPA"), preauth.policy.administrator?.name],
          [t("Member number"), preauth.policy.member_number],
          [t("Diagnosis"), preauth.diagnosis],
          [t("Planned procedure"), preauth.procedure],
          [t("Requested"), formatMoney(preauth.requested_amount)],
          [t("Approved"), formatMoney(preauth.approved_amount)],
          [t("Submitted"), formatDate(preauth.submitted_on)],
          [t("Valid until"), formatDate(preauth.valid_until)],
          [t("Payer's approval number"), preauth.payer_reference],
          [t("Total approved"), formatMoney(preauth.total_approved_amount)],
        ]}
      />
      {preauth.note && <p className="wrap-anywhere">{preauth.note}</p>}
      {preauth.parent && (
        <p>
          <TextLink to={`${base}/preauthorizations/${preauth.parent}`}>
            {t("Open the original request")}
          </TextLink>
        </p>
      )}
      {preauth.enhancements.length > 0 && (
        <Section title={t("Enhancements")}>
          <Rows
            rows={preauth.enhancements}
            columns={[
              {
                label: t("Reason"),
                cell: (row) => (
                  <TextLink to={`${base}/preauthorizations/${row.id}`}>
                    {row.note || t("View")}
                  </TextLink>
                ),
              },
              {
                label: t("Status"),
                cell: (row) => <StatusBadge status={row.status} />,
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
            ]}
          />
        </Section>
      )}
      <History events={preauth.events ?? []} />
    </PageFrame>
  );
}

/** The Insurance tab on an encounter. */
export function EncounterInsurance({
  encounterId,
  patientId,
}: {
  encounterId: string;
  patientId: string;
}) {
  const t = useT();
  const { can, facilityId } = useInsurance();
  const policies = usePolicies(patientId);
  const query = useInsuranceQuery<Page<PreAuth>>(
    `preauthorization/?encounter=${encodeURIComponent(encounterId)}&limit=200`,
  );
  const active = (policies.data?.results ?? []).filter(
    (row) => row.status === "active",
  );
  return (
    <div className="flex flex-col gap-6 py-4">
      <ManualNote />
      <p>
        <TextLink
          to={`/facility/${facilityId}/insurance/patients/${patientId}`}
        >
          {t("Open this patient's claims")}
        </TextLink>
      </p>
      <Section
        title={t("Pre-authorisations")}
        actions={
          can.write &&
          active.length > 0 && (
            <PreAuthForm encounterId={encounterId} policies={active} />
          )
        }
      >
        {query.error ? (
          <LoadError error={query.error} retry={() => query.refetch()} />
        ) : !query.data ? (
          <Loading />
        ) : query.data.count === 0 ? (
          <Nothing
            title={t("No pre-authorisations")}
            text={
              active.length
                ? t(
                    "Ask the payer to approve planned treatment before it starts.",
                  )
                : t("Add an active policy first.")
            }
          />
        ) : (
          <PreAuthTable rows={query.data.results} />
        )}
      </Section>
      <Policies patientId={patientId} />
    </div>
  );
}
