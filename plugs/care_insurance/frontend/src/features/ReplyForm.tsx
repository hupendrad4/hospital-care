import { useState } from "react";
import type { ClaimDetail } from "../api/types";
import { ActionDialog, Field } from "../components/ActionDialog";
import { useInsuranceMutation, useT } from "../context";
import { formatMoney } from "../lib/money";

/**
 * Records a reply to a query, or a resubmission. The amounts can be lowered
 * because the patient may have paid part of an invoice since it was claimed.
 */
export function ReplyForm({
  claim,
  action,
  title,
  label,
}: {
  claim: ClaimDetail;
  action: "respond" | "resubmit";
  title: string;
  label: string;
}) {
  const t = useT();
  const save = useInsuranceMutation(`claim/${claim.id}/${action}/`);
  const [amounts, setAmounts] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      claim.items.map((item) => [item.invoice.id, item.claimed_amount]),
    ),
  );
  return (
    <ActionDialog
      trigger={title}
      title={title}
      submitLabel={title}
      description={t(
        "Do this after replying to the payer yourself. Lower an amount if the patient has paid part of the invoice since.",
      )}
      fields={[{ name: "note", label, type: "textarea", required: true }]}
      onSubmit={(values) =>
        save.mutateAsync({
          body: {
            note: values.note,
            items: claim.items.map((item) => ({
              invoice: item.invoice.id,
              claimed_amount: amounts[item.invoice.id].trim(),
            })),
          },
        })
      }
    >
      {claim.items.map((item) => (
        <Field
          key={item.invoice.id}
          spec={{
            name: item.invoice.id,
            type: "money",
            required: true,
            label: t("Amount to claim on {{invoice}}", {
              invoice: item.invoice.number || item.invoice.id.slice(0, 8),
            }),
            hint: t("Total {{amount}}", {
              amount: formatMoney(item.invoice_total),
            }),
          }}
          value={amounts[item.invoice.id] ?? ""}
          onChange={(value) =>
            setAmounts({ ...amounts, [item.invoice.id]: value })
          }
        />
      ))}
    </ActionDialog>
  );
}
