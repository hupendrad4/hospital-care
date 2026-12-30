import { FileImage } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type {
  Page,
  PatientRequest,
  PatientRequestDetail,
  Payer,
} from "../api/types";
import { ActionDialog, type FieldSpec } from "../components/ActionDialog";
import {
  Facts,
  LoadError,
  Loading,
  Nothing,
  PageFrame,
  TextLink,
} from "../components/Common";
import { FilterSelect } from "../components/Filters";
import { InsuranceNav } from "../components/InsuranceNav";
import { Rows } from "../components/Worklist";
import {
  useInsurance,
  useInsuranceMutation,
  useInsuranceQuery,
  useT,
} from "../context";
import { formatDate, formatDateTime } from "../lib/dates";
import { label, RELATIONSHIPS } from "../lib/labels";
import { NoteAction } from "./shared";

const COLORS = {
  new: "blue",
  accepted: "green",
  refused: "destructive",
  withdrawn: "secondary",
} as const;

function RequestStatus({ status }: { status: PatientRequest["status"] }) {
  const t = useT();
  const names = {
    new: t("Waiting for us"),
    accepted: t("Accepted"),
    refused: t("Not accepted"),
    withdrawn: t("Taken back by the patient"),
  };
  return (
    <Badge variant={COLORS[status]} size="sm">
      {names[status]}
    </Badge>
  );
}

/** What patients sent from their own account. */
export function RequestsPage() {
  const t = useT();
  const { facilityId } = useInsurance();
  const [status, setStatus] = useState("new");
  const query = useInsuranceQuery<{ requests: PatientRequest[] }>(
    `request/?status=${status}`,
  );
  return (
    <PageFrame title={t("Insurance")}>
      <InsuranceNav current="requests" />
      <p className="text-sm text-muted-foreground">
        {t(
          "Patients send their insurance card from their own account. Check it before you accept it. The patient sees your answer.",
        )}
      </p>
      <FilterSelect
        label={t("Status")}
        value={status}
        onChange={setStatus}
        options={[{ value: "new", label: t("Waiting for us") }]}
      />
      {query.error ? (
        <LoadError error={query.error} retry={() => query.refetch()} />
      ) : !query.data ? (
        <Loading />
      ) : query.data.requests.length === 0 ? (
        <Nothing
          title={t("No requests from patients")}
          text={t("New ones appear here by themselves.")}
        />
      ) : (
        <Rows
          rows={query.data.requests}
          columns={[
            {
              label: t("Patient"),
              cell: (row) => (
                <TextLink
                  to={`/facility/${facilityId}/insurance/requests/${row.id}`}
                >
                  {row.patient.name}
                </TextLink>
              ),
            },
            { label: t("Payer"), cell: (row) => row.payer_name },
            {
              label: t("Status"),
              cell: (row) => <RequestStatus status={row.status} />,
            },
            {
              label: t("Planned for"),
              cell: (row) => formatDate(row.planned_on),
            },
            { label: t("Sent"), cell: (row) => formatDateTime(row.sent_at) },
          ]}
        />
      )}
    </PageFrame>
  );
}

const NEW = "new";
const NONE = "none";

function Accept({ request }: { request: PatientRequestDetail }) {
  const t = useT();
  const save = useInsuranceMutation(`request/${request.id}/accept/`);
  const payers = useInsuranceQuery<Page<Payer>>(
    "payer/?is_active=true&limit=200&ordering=name",
  );
  const { policies, encounter } = request;
  const same = (value: string) => value.replace(/\W/g, "").toLowerCase();
  // Another number is another policy: never choose that one by itself.
  const [existing, setExisting] = useState(
    policies.find(
      (row) =>
        request.member_number &&
        same(row.member_number) === same(request.member_number),
    )?.id ?? NEW,
  );
  const isNew = existing === NEW;
  const rows = payers.data?.results ?? [];
  const option = (row: { id: string; name: string }) => ({
    value: row.id,
    label: row.name,
  });
  const policyFields: FieldSpec[] = [
    {
      name: "payer",
      label: t("Payer"),
      type: "select",
      required: true,
      options: rows.filter((row) => row.payer_type !== "tpa").map(option),
      hint: request.payer
        ? undefined
        : t(
            "The patient wrote {{name}}. If it is missing, add it under Payers first.",
            {
              name: request.payer_name,
            },
          ),
    },
    {
      name: "administrator",
      label: t("TPA"),
      type: "select",
      hint: t("The company that handles claims for the insurer, if any."),
      options: [
        { value: NONE, label: t("None") },
        ...rows.filter((row) => row.payer_type === "tpa").map(option),
      ],
    },
    { name: "member_number", label: t("Member number"), required: true },
    { name: "policyholder_name", label: t("Policyholder's name") },
    {
      name: "relationship",
      label: t("Patient's relationship to the policyholder"),
      type: "select",
      required: true,
      options: RELATIONSHIPS.map((value) => ({
        value,
        label: t(label(value)),
      })),
    },
    {
      name: "valid_from",
      label: t("Valid from"),
      type: "date",
      required: true,
    },
    { name: "valid_to", label: t("Valid to"), type: "date", required: true },
    { name: "sum_insured", label: t("Sum insured"), type: "money" },
  ];
  const approvalFields: FieldSpec[] = encounter
    ? [
        {
          name: "diagnosis",
          label: t("Diagnosis"),
          type: "textarea",
          hint: t(
            "The patient has an open visit here. Fill in the diagnosis and amount to prepare the request for approval now, or leave both empty.",
          ),
        },
        { name: "procedure", label: t("Planned procedure") },
        {
          name: "requested_amount",
          label: t("Requested amount"),
          type: "money",
        },
      ]
    : [];
  return (
    <ActionDialog
      trigger={t("Accept")}
      title={t("Accept the patient's insurance")}
      description={t(
        "Enter what the card or the insurer says, not only what the patient wrote.",
      )}
      submitLabel={t("Accept")}
      variant="primary"
      wide
      fields={[
        ...(isNew ? policyFields : []),
        ...approvalFields,
        {
          name: "reply",
          label: t("Message to the patient"),
          type: "textarea",
        },
      ]}
      initial={{
        payer: request.payer?.id ?? "",
        administrator: NONE,
        member_number: request.member_number,
        policyholder_name: request.policyholder_name,
        relationship: request.relationship,
        valid_from: "",
        valid_to: request.valid_to ?? "",
      }}
      onSubmit={(values) => {
        const clean = (name: string) => values[name]?.trim() || null;
        const wantsApproval = clean("diagnosis") || clean("requested_amount");
        if (wantsApproval && !(clean("diagnosis") && clean("requested_amount")))
          throw new Error(
            t("Fill in both the diagnosis and the amount, or neither."),
          );
        return save.mutateAsync({
          body: {
            ...(isNew
              ? {
                  new_policy: {
                    payer: values.payer,
                    administrator:
                      values.administrator === NONE
                        ? null
                        : values.administrator,
                    member_number: values.member_number,
                    policyholder_name: clean("policyholder_name"),
                    relationship: values.relationship,
                    valid_from: values.valid_from,
                    valid_to: values.valid_to,
                    sum_insured: clean("sum_insured"),
                  },
                }
              : { policy: existing }),
            ...(wantsApproval && {
              approval: {
                encounter,
                diagnosis: clean("diagnosis"),
                procedure: clean("procedure"),
                requested_amount: clean("requested_amount"),
              },
            }),
            reply: clean("reply"),
          },
        });
      }}
    >
      {policies.length > 0 && (
        <FilterSelect
          label={t("Policy")}
          value={isNew ? "" : existing}
          onChange={(value) => setExisting(value || NEW)}
          all={t("A new policy")}
          options={policies.map((row) => ({
            value: row.id,
            label: `${row.payer.name}, ${row.member_number}`,
          }))}
        />
      )}
    </ActionDialog>
  );
}

export function RequestPage({ requestId }: { requestId: string }) {
  const t = useT();
  const { facilityId, can } = useInsurance();
  const base = `/facility/${facilityId}/insurance`;
  const query = useInsuranceQuery<PatientRequestDetail>(
    `request/${encodeURIComponent(requestId)}/`,
  );
  if (query.error)
    return <LoadError error={query.error} retry={() => query.refetch()} />;
  const request = query.data;
  if (!request) return <Loading />;
  const waiting = request.status === "new";
  return (
    <PageFrame
      title={request.patient.name}
      badge={<RequestStatus status={request.status} />}
      back={{ to: `${base}/requests`, label: t("From patients") }}
      actions={
        can.write &&
        waiting && (
          <>
            <NoteAction
              path={`request/${request.id}/refuse/`}
              title={t("Do not accept")}
              field="reply"
              label={t("Why? The patient reads this.")}
              destructive
            />
            <Accept request={request} />
          </>
        )
      }
    >
      <Facts
        items={[
          [t("Payer"), request.payer_name],
          [t("Member number"), request.member_number || "-"],
          [
            t("Patient's relationship to the policyholder"),
            t(label(request.relationship)),
          ],
          [t("Policyholder's name"), request.policyholder_name || "-"],
          [t("Planned for"), formatDate(request.planned_on)],
          [t("Treatment, in the patient's words"), request.reason || "-"],
          [t("Sent"), formatDateTime(request.sent_at)],
          [
            t("The patient agreed to sharing"),
            formatDateTime(request.agreed_at),
          ],
        ]}
      />
      {request.card_url && (
        <Button asChild variant="outline" className="w-fit">
          <a href={request.card_url} target="_blank" rel="noreferrer">
            <FileImage aria-hidden />
            {t("Open the photo of the card")}
          </a>
        </Button>
      )}
      {request.reply && (
        <p>
          {t("Our answer")}: {request.reply}
        </p>
      )}
      <p>
        <TextLink to={`${base}/patients/${request.patient.id}`}>
          {t("Policies, approvals and claims of this patient")}
        </TextLink>
      </p>
      {waiting && !request.payer && (
        <p className="text-sm text-muted-foreground">
          {t("This payer is not in your list yet.")}{" "}
          <TextLink to={`${base}/payers`}>{t("Payers")}</TextLink>
        </p>
      )}
      {!waiting && request.decided_at && (
        <p className="text-sm text-muted-foreground">
          {t("Answered {{date}}", {
            date: formatDateTime(request.decided_at),
          })}
        </p>
      )}
    </PageFrame>
  );
}
