import { Trash2 } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { ClaimDetail } from "../api/types";
import { ActionDialog, Field } from "../components/ActionDialog";
import { useInsuranceMutation, useT } from "../context";
import { DEDUCTION_REASONS, label } from "../lib/labels";
import { formatMoney, fromPaise, isAmount, sumPaise } from "../lib/money";

interface Row {
  key: number;
  amount: string;
  reason: string;
  borne_by: string;
}

let nextKey = 0;
const newRow = (row: Partial<Row> = {}): Row => ({
  amount: "",
  reason: "non_payable_item",
  borne_by: "patient",
  ...row,
  key: nextKey++,
});

/** Records the payer's approval, or corrects one already recorded. */
export function DecisionForm({
  claim,
  revise = false,
}: {
  claim: ClaimDetail;
  revise?: boolean;
}) {
  const t = useT();
  const [approved, setApproved] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      claim.items.map((item) => [
        item.invoice.id,
        item.approved_amount ?? item.claimed_amount,
      ]),
    ),
  );
  const [rows, setRows] = useState<Row[]>(() =>
    claim.deductions.map(({ amount, reason, borne_by }) =>
      newRow({ amount, reason, borne_by }),
    ),
  );
  const save = useInsuranceMutation(
    `claim/${claim.id}/${revise ? "revise_decision" : "approve"}/`,
  );
  const short =
    sumPaise([claim.claimed_amount]) - sumPaise(Object.values(approved));
  const left = short - sumPaise(rows.map((row) => row.amount));
  const setRow = (key: number, change: Partial<Row>) =>
    setRows((old) =>
      old.map((row) => (row.key === key ? { ...row, ...change } : row)),
    );

  return (
    <ActionDialog
      wide
      variant={revise ? "outline" : "primary"}
      trigger={revise ? t("Revise decision") : t("Record approval")}
      title={revise ? t("Revise decision") : t("Record approval")}
      description={t(
        "Enter the amounts from the payer's letter. Explain every rupee that was not approved with a deduction.",
      )}
      submitLabel={revise ? t("Save revision") : t("Record approval")}
      fields={[
        ...(revise
          ? [
              {
                name: "reason",
                label: t("Reason for the change"),
                type: "textarea" as const,
                required: true,
              },
            ]
          : []),
        { name: "payer_reference", label: t("Payer's claim reference") },
        { name: "note", label: t("Note"), type: "textarea" },
      ]}
      initial={{ payer_reference: claim.payer_reference ?? "" }}
      onSubmit={(values) => {
        const amounts = [
          ...Object.values(approved),
          ...rows.map((row) => row.amount),
        ];
        if (!amounts.every(isAmount))
          throw new Error(t("Enter an amount in every amount field"));
        return save.mutateAsync({
          body: {
            items: claim.items.map((item) => ({
              invoice: item.invoice.id,
              approved_amount: approved[item.invoice.id].trim(),
            })),
            deductions: rows.map(({ amount, reason, borne_by }) => ({
              amount: amount.trim(),
              reason,
              borne_by,
            })),
            payer_reference: values.payer_reference?.trim() || null,
            note: values.note?.trim() || null,
            ...(revise && { reason: values.reason }),
          },
        });
      }}
    >
      {claim.items.map((item) => (
        <Field
          key={item.invoice.id}
          spec={{
            name: item.invoice.id,
            type: "money",
            required: true,
            label: t("Approved on {{invoice}}", {
              invoice: item.invoice.number || item.invoice.id.slice(0, 8),
            }),
            hint: t("Claimed {{amount}}", {
              amount: formatMoney(item.claimed_amount),
            }),
          }}
          value={approved[item.invoice.id] ?? ""}
          onChange={(value) =>
            setApproved({ ...approved, [item.invoice.id]: value })
          }
        />
      ))}
      <fieldset className="flex min-w-0 flex-col gap-3">
        <legend className="pb-2 font-medium">{t("Deductions")}</legend>
        {rows.map((row) => (
          <div
            key={row.key}
            className="grid items-end gap-3 rounded-md border p-3 sm:grid-cols-2"
          >
            <Field
              spec={{
                name: "amount",
                label: t("Amount"),
                type: "money",
                required: true,
              }}
              value={row.amount}
              onChange={(amount) => setRow(row.key, { amount })}
            />
            <Field
              spec={{
                name: "reason",
                label: t("Reason"),
                type: "select",
                options: DEDUCTION_REASONS.map((value) => ({
                  value,
                  label: t(label(value)),
                })),
              }}
              value={row.reason}
              onChange={(reason) => setRow(row.key, { reason })}
            />
            <Field
              spec={{
                name: "borne_by",
                label: t("Who bears it"),
                type: "select",
                options: [
                  { value: "patient", label: t("Patient pays") },
                  { value: "hospital", label: t("Hospital writes off") },
                ],
              }}
              value={row.borne_by}
              onChange={(borne_by) => setRow(row.key, { borne_by })}
            />
            <Button
              type="button"
              variant="ghost"
              onClick={() =>
                setRows((old) => old.filter((other) => other.key !== row.key))
              }
            >
              <Trash2 aria-hidden />
              {t("Remove deduction")}
            </Button>
          </div>
        ))}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Button
            type="button"
            variant="outline"
            onClick={() =>
              setRows((old) => [
                ...old,
                newRow({ amount: left > 0n ? fromPaise(left) : "" }),
              ])
            }
          >
            {t("Add deduction")}
          </Button>
          <p className="font-medium tabular-nums" aria-live="polite">
            {t("Still to explain: {{amount}}", {
              amount: formatMoney(fromPaise(left)),
            })}
          </p>
        </div>
      </fieldset>
    </ActionDialog>
  );
}
