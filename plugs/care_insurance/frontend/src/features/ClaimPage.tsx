import { Badge } from "@/components/ui/badge";
import type { ClaimDetail, Settlement } from "../api/types";
import { ActionDialog } from "../components/ActionDialog";
import {
  Facts,
  History,
  LoadError,
  Loading,
  ManualNote,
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
import { label, PAYMENT_METHODS } from "../lib/labels";
import { formatMoney } from "../lib/money";
import { ClaimForm } from "./ClaimForm";
import { DecisionForm } from "./DecisionForm";
import { Documents } from "./Documents";
import { ReplyForm } from "./ReplyForm";
import { NoteAction, SubmitAction } from "./shared";

function SettleDialog({ claim }: { claim: ClaimDetail }) {
  const t = useT();
  const save = useInsuranceMutation(`claim/${claim.id}/settle/`);
  return (
    <ActionDialog
      trigger={t("Record settlement")}
      title={t("Record settlement")}
      description={t(
        "Record money that has already reached the hospital. Still owed: {{amount}}.",
        { amount: formatMoney(claim.outstanding_amount) },
      )}
      submitLabel={t("Record settlement")}
      variant="primary"
      fields={[
        {
          name: "amount",
          label: t("Amount"),
          type: "money",
          required: true,
          hint: t("Enter the full amount before any tax the payer deducted."),
        },
        {
          name: "reference_number",
          label: t("Bank or payment reference"),
          required: true,
        },
        {
          name: "payment_date",
          label: t("Payment date"),
          type: "date",
          required: true,
          max: todayInput(),
        },
        {
          name: "method",
          label: t("Payment method"),
          type: "select",
          options: Object.entries(PAYMENT_METHODS).map(([value, text]) => ({
            value,
            label: t(text),
          })),
        },
        {
          name: "post_to_care",
          label: t("Add this payment to the patient's account"),
          type: "select",
          hint: t(
            "Choose No only if this money is already recorded here, and say so in the note.",
          ),
          options: [
            { value: "true", label: t("Yes") },
            { value: "false", label: t("No, it is already recorded") },
          ],
        },
        { name: "note", label: t("Note"), type: "textarea" },
      ]}
      initial={{
        amount: claim.outstanding_amount,
        payment_date: todayInput(),
        method: "ddpo",
        post_to_care: "true",
      }}
      onSubmit={(values) =>
        save.mutateAsync({
          body: {
            amount: values.amount.trim(),
            reference_number: values.reference_number.trim(),
            payment_date: values.payment_date,
            method: values.method,
            post_to_care: values.post_to_care === "true",
            note: values.note?.trim() || null,
          },
        })
      }
    />
  );
}

function ReverseDialog({
  claim,
  settlement,
}: {
  claim: ClaimDetail;
  settlement: Settlement;
}) {
  const t = useT();
  const save = useInsuranceMutation(`claim/${claim.id}/reverse_settlement/`);
  return (
    <ActionDialog
      trigger={t("Reverse")}
      title={t("Reverse settlement {{reference}}", {
        reference: settlement.reference_number,
      })}
      description={t(
        "Use this to correct a mistake. The linked payment is marked as entered in error.",
      )}
      submitLabel={t("Reverse settlement")}
      variant="ghost"
      destructive
      fields={[
        {
          name: "reason",
          label: t("Reason"),
          type: "textarea",
          required: true,
        },
      ]}
      onSubmit={(values) =>
        save.mutateAsync({
          body: { settlement: settlement.id, reason: values.reason },
        })
      }
    />
  );
}

function Actions({ claim }: { claim: ClaimDetail }) {
  const t = useT();
  const { can } = useInsurance();
  const path = `claim/${claim.id}/`;
  const is = (...statuses: string[]) => statuses.includes(claim.status);
  const paid = claim.settlements.some((row) => !row.is_reversed);
  return (
    <>
      {can.write && is("draft") && (
        <>
          {can.read_invoices && (
            <ClaimForm
              key={claim.items.map((i) => i.invoice.id).join()}
              patientId={claim.patient.id}
              claim={claim}
            />
          )}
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
        <ReplyForm
          key={claim.events[0]?.id}
          claim={claim}
          action="respond"
          title={t("Record our reply")}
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
          <DecisionForm claim={claim} />
        </>
      )}
      {can.write && is("rejected", "partially_approved") && !paid && (
        <ReplyForm
          key={claim.events[0]?.id}
          claim={claim}
          action="resubmit"
          title={t("Mark as resubmitted")}
          label={t("What changed since the last submission?")}
        />
      )}
      {can.decide &&
        is(
          "approved",
          "partially_approved",
          "partially_settled",
          "settled",
        ) && <DecisionForm key={claim.events[0]?.id} claim={claim} revise />}
      {can.settle &&
        is("approved", "partially_approved", "partially_settled") && (
          <SettleDialog claim={claim} />
        )}
      {can.write &&
        !paid &&
        is(
          "draft",
          "submitted",
          "queried",
          "approved",
          "partially_approved",
          "rejected",
        ) && (
          <NoteAction
            path={`${path}cancel/`}
            title={t("Cancel claim")}
            field="reason"
            label={t("Reason")}
            destructive
          />
        )}
    </>
  );
}

export function ClaimPage({ claimId }: { claimId: string }) {
  const t = useT();
  const { facilityId, can } = useInsurance();
  const base = `/facility/${facilityId}/insurance`;
  const query = useInsuranceQuery<ClaimDetail>(
    `claim/${encodeURIComponent(claimId)}/`,
  );
  if (query.error)
    return <LoadError error={query.error} retry={() => query.refetch()} />;
  const claim = query.data;
  if (!claim) return <Loading />;
  return (
    <PageFrame
      title={claim.number}
      badge={<StatusBadge status={claim.status} />}
      back={{ to: base, label: t("Claims") }}
      actions={<Actions claim={claim} />}
    >
      <ManualNote />
      <Facts
        items={[
          [
            t("Patient"),
            <TextLink key="patient" to={`${base}/patients/${claim.patient.id}`}>
              {claim.patient.name}
            </TextLink>,
          ],
          [t("Payer"), claim.payer.name],
          [t("TPA"), claim.administrator?.name],
          [t("Member number"), claim.member_number],
          [t("Submitted"), formatDate(claim.submitted_on)],
          [t("Days waiting"), claim.days_outstanding],
          [t("Payer's claim reference"), claim.payer_reference],
          [
            t("Pre-authorisation"),
            claim.preauthorization && (
              <TextLink
                key="preauth"
                to={`${base}/preauthorizations/${claim.preauthorization.id}`}
              >
                {claim.preauthorization.payer_reference || t("View")}
              </TextLink>
            ),
          ],
        ]}
      />
      <Section title={t("Amounts")}>
        <Facts
          items={[
            [t("Invoiced"), formatMoney(claim.invoiced_amount)],
            [t("Claimed"), formatMoney(claim.claimed_amount)],
            [t("Approved"), formatMoney(claim.approved_amount)],
            [t("Deducted"), formatMoney(claim.deducted_amount)],
            [t("Settled"), formatMoney(claim.settled_amount)],
            [t("Still owed by payer"), formatMoney(claim.outstanding_amount)],
            [
              t("Patient's share, including any already paid"),
              formatMoney(claim.patient_payable_amount),
            ],
            [
              t("Hospital writes off"),
              formatMoney(claim.hospital_borne_amount),
            ],
          ]}
        />
        {claim.hospital_borne_amount &&
          !/^0(\.0+)?$/.test(claim.hospital_borne_amount) && (
            <p className="text-sm text-muted-foreground">
              {t(
                "This plugin does not change the invoice. Record the write-off as a discount or credit note in Billing.",
              )}
            </p>
          )}
        <Rows
          rows={claim.items.map((item) => ({ ...item, id: item.invoice.id }))}
          columns={[
            {
              label: t("Invoice"),
              cell: (row) => (
                <TextLink
                  to={`/facility/${facilityId}/billing/invoices/${row.invoice.id}`}
                >
                  {row.invoice.number || t("View")}
                </TextLink>
              ),
            },
            {
              label: t("Invoice total"),
              cell: (row) => formatMoney(row.invoice_total),
              amount: true,
            },
            {
              label: t("Claimed"),
              cell: (row) => formatMoney(row.claimed_amount),
              amount: true,
            },
            {
              label: t("Approved"),
              cell: (row) => formatMoney(row.approved_amount),
              amount: true,
            },
            {
              label: t("Settled"),
              cell: (row) => formatMoney(row.settled_amount),
              amount: true,
            },
          ]}
        />
      </Section>
      {claim.deductions.length > 0 && (
        <Section title={t("Deductions")}>
          <Rows
            rows={claim.deductions}
            columns={[
              { label: t("Reason"), cell: (row) => t(label(row.reason)) },
              {
                label: t("Who bears it"),
                cell: (row) =>
                  row.borne_by === "hospital"
                    ? t("Hospital writes off")
                    : t("Patient pays"),
              },
              { label: t("Note"), cell: (row) => row.note ?? "-" },
              {
                label: t("Amount"),
                cell: (row) => formatMoney(row.amount),
                amount: true,
              },
            ]}
          />
        </Section>
      )}
      {claim.settlements.length > 0 && (
        <Section title={t("Settlements")}>
          <Rows
            rows={claim.settlements}
            columns={[
              { label: t("Reference"), cell: (row) => row.reference_number },
              { label: t("Date"), cell: (row) => formatDate(row.payment_date) },
              {
                label: t("Method"),
                cell: (row) => t(PAYMENT_METHODS[row.method] ?? row.method),
              },
              {
                label: t("Status"),
                cell: (row) => (
                  <Badge
                    variant={row.is_reversed ? "secondary" : "green"}
                    size="sm"
                  >
                    {row.is_reversed
                      ? t("Reversed")
                      : row.posted_to_care
                        ? t("In patient's account")
                        : t("Not posted to patient's account")}
                  </Badge>
                ),
              },
              {
                label: t("Amount"),
                cell: (row) => formatMoney(row.amount),
                amount: true,
              },
              ...(can.settle
                ? [
                    {
                      label: t("Actions"),
                      cell: (row: Settlement) =>
                        row.is_reversed ? (
                          "-"
                        ) : (
                          <ReverseDialog claim={claim} settlement={row} />
                        ),
                    },
                  ]
                : []),
            ]}
          />
        </Section>
      )}
      <Documents claim={claim} />
      {claim.submissions.length > 0 && (
        <Section title={t("Submissions")}>
          <Rows
            rows={claim.submissions}
            columns={[
              { label: t("Version"), cell: (row) => row.revision },
              { label: t("Date"), cell: (row) => formatDate(row.submitted_on) },
              { label: t("Note"), cell: (row) => row.note ?? "-" },
              {
                label: t("Claimed"),
                cell: (row) => formatMoney(row.claimed_amount),
                amount: true,
              },
            ]}
          />
        </Section>
      )}
      <History events={claim.events} />
    </PageFrame>
  );
}
