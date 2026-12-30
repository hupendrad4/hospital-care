import { Badge } from "@/components/ui/badge";
import type { Page, Payer, Policy } from "../api/types";
import {
  ActionDialog,
  toBody,
  type FieldSpec,
} from "../components/ActionDialog";
import { LoadError, Loading, Nothing, Section } from "../components/Common";
import { Rows } from "../components/Worklist";
import {
  useInsurance,
  useInsuranceMutation,
  useInsuranceQuery,
  useT,
} from "../context";
import { formatDate } from "../lib/dates";
import { label, RELATIONSHIPS } from "../lib/labels";
import { formatMoney } from "../lib/money";

const NONE = "none";

function PolicyDialog({
  patientId,
  policy,
}: {
  patientId: string;
  policy?: Policy;
}) {
  const t = useT();
  const payers = useInsuranceQuery<Page<Payer>>(
    "payer/?is_active=true&limit=200&ordering=name",
  );
  const save = useInsuranceMutation(
    policy ? `policy/${policy.id}/` : "policy/",
  );
  const active = payers.data?.results ?? [];
  const option = (row: { id: string; name: string }) => ({
    value: row.id,
    label: row.name,
  });
  const administrators = active.filter((row) => row.payer_type === "tpa");
  // Keep a TPA that is no longer in use selectable on the policy that has it.
  const current = policy?.administrator;
  if (current && !administrators.some((row) => row.id === current.id))
    administrators.push(current as Payer);
  const fields: FieldSpec[] = [
    ...(policy
      ? []
      : [
          {
            name: "payer",
            label: t("Payer"),
            type: "select" as const,
            required: true,
            options: active
              .filter((row) => row.payer_type !== "tpa")
              .map(option),
          },
        ]),
    {
      name: "administrator",
      label: t("TPA"),
      type: "select",
      hint: t("The company that handles claims for the insurer, if any."),
      options: [
        { value: NONE, label: t("None") },
        ...administrators.map(option),
      ],
    },
    { name: "member_number", label: t("Member number"), required: true },
    { name: "policy_number", label: t("Policy number") },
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
    ...(policy
      ? [
          {
            name: "status",
            label: t("Status"),
            type: "select" as const,
            options: ["active", "inactive"].map((value) => ({
              value,
              label: t(label(value)),
            })),
          },
        ]
      : []),
    { name: "note", label: t("Note"), type: "textarea" },
  ];
  return (
    <ActionDialog
      trigger={policy ? t("Edit") : t("Add policy")}
      title={policy ? t("Edit policy") : t("Add policy")}
      variant={policy ? "ghost" : "outline"}
      fields={fields}
      initial={
        policy
          ? {
              administrator: policy.administrator?.id ?? NONE,
              member_number: policy.member_number,
              policy_number: policy.policy_number ?? "",
              policyholder_name: policy.policyholder_name ?? "",
              relationship: policy.relationship,
              valid_from: policy.valid_from,
              valid_to: policy.valid_to,
              sum_insured: policy.sum_insured ?? "",
              status: policy.status,
              note: policy.note ?? "",
            }
          : { administrator: NONE, relationship: "self" }
      }
      onSubmit={({ administrator, ...values }) => {
        if (!policy && !values.payer) throw new Error(t("Choose a payer"));
        return save.mutateAsync({
          method: policy ? "PATCH" : "POST",
          body: {
            ...toBody(values),
            administrator: administrator === NONE ? null : administrator,
            ...(!policy && { patient: patientId }),
          },
        });
      }}
    />
  );
}

export function usePolicies(patientId: string) {
  return useInsuranceQuery<Page<Policy>>(
    `policy/?patient=${encodeURIComponent(patientId)}&limit=200`,
  );
}

export function Policies({ patientId }: { patientId: string }) {
  const t = useT();
  const { can } = useInsurance();
  const query = usePolicies(patientId);
  return (
    <Section
      title={t("Policies")}
      actions={can.write && <PolicyDialog patientId={patientId} />}
    >
      {query.error ? (
        <LoadError error={query.error} retry={() => query.refetch()} />
      ) : !query.data ? (
        <Loading />
      ) : query.data.count === 0 ? (
        <Nothing
          title={t("No policies")}
          text={t("Add the patient's policy from their insurance card.")}
        />
      ) : (
        <Rows
          rows={query.data.results}
          columns={[
            {
              label: t("Payer"),
              cell: (row) => (
                <>
                  {row.payer.name}
                  {row.administrator && (
                    <span className="block text-muted-foreground">
                      {t("TPA: {{name}}", { name: row.administrator.name })}
                    </span>
                  )}
                </>
              ),
            },
            { label: t("Member number"), cell: (row) => row.member_number },
            {
              label: t("Relationship"),
              cell: (row) => t(label(row.relationship)),
            },
            {
              label: t("Validity"),
              cell: (row) =>
                `${formatDate(row.valid_from)} - ${formatDate(row.valid_to)}`,
            },
            {
              label: t("Sum insured"),
              cell: (row) => formatMoney(row.sum_insured),
              amount: true,
            },
            {
              label: t("Status"),
              cell: (row) => (
                <Badge
                  variant={row.is_in_force ? "green" : "secondary"}
                  size="sm"
                >
                  {row.is_in_force ? t("In force") : t("Not in force")}
                </Badge>
              ),
            },
            ...(can.write
              ? [
                  {
                    label: t("Actions"),
                    cell: (row: Policy) => (
                      <PolicyDialog
                        key={row.id}
                        patientId={patientId}
                        policy={row}
                      />
                    ),
                  },
                ]
              : []),
          ]}
        />
      )}
    </Section>
  );
}
