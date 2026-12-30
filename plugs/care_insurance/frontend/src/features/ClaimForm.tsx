import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { Input } from "@/components/ui/input";
import type {
  ClaimDetail,
  EligibleInvoice,
  Page,
  Policy,
  PreAuth,
} from "../api/types";
import { ActionDialog } from "../components/ActionDialog";
import { LoadError, Loading } from "../components/Common";
import {
  useInsurance,
  useInsuranceMutation,
  useInsuranceQuery,
  useT,
} from "../context";
import { formatMoney, fromPaise, isAmount, sumPaise } from "../lib/money";

const NONE = "none";

interface Line {
  id: string;
  number: string | null;
  account: string;
  accountName?: string;
  total: string;
  /** What CARE says is unpaid; unknown for a line already on this claim. */
  due?: string;
}

/** Creates a claim, or edits a draft. Amounts are keyed by invoice. */
export function ClaimForm({
  patientId,
  policies = [],
  claim,
}: {
  patientId: string;
  policies?: Policy[];
  claim?: ClaimDetail;
}) {
  const t = useT();
  const navigate = useNavigate();
  const { facilityId } = useInsurance();
  const saved = Object.fromEntries(
    claim?.items.map((item) => [item.invoice.id, item.claimed_amount]) ?? [],
  );
  const [amounts, setAmounts] = useState<Record<string, string>>(saved);
  const patient = encodeURIComponent(patientId);
  const invoices = useInsuranceQuery<{ results: EligibleInvoice[] }>(
    `claim/eligible_invoices/?patient=${patient}`,
  );
  const preauths = useInsuranceQuery<Page<PreAuth>>(
    `preauthorization/?patient=${patient}&status=approved,partially_approved&limit=200`,
  );
  const save = useInsuranceMutation<ClaimDetail>(
    claim ? `claim/${claim.id}/` : "claim/",
  );

  const lines: Line[] = [
    ...(claim?.items.map((item) => ({
      id: item.invoice.id,
      number: item.invoice.number,
      account: claim.account,
      total: item.invoice_total,
    })) ?? []),
    ...(invoices.data?.results ?? [])
      .filter((row) => !claim || row.account.id === claim.account)
      .map((row) => ({
        id: row.id,
        number: row.number ?? row.title,
        account: row.account.id,
        accountName: row.account.name,
        total: row.total_gross,
        due: row.outstanding_amount,
      })),
  ];
  const chosen = lines.filter((line) => line.id in amounts);
  const account = chosen[0]?.account;
  const total = fromPaise(sumPaise(chosen.map((line) => amounts[line.id])));

  const toggle = (line: Line) =>
    setAmounts(({ [line.id]: old, ...rest }) =>
      old === undefined
        ? { ...rest, [line.id]: saved[line.id] ?? line.due ?? "" }
        : rest,
    );

  return (
    <ActionDialog
      wide
      trigger={claim ? t("Edit draft") : t("New claim")}
      title={claim ? t("Edit draft claim") : t("New claim")}
      description={t(
        "Choose the invoices to claim. They must belong to one account, and an invoice can be on only one active claim.",
      )}
      submitLabel={claim ? t("Save draft") : t("Create draft")}
      fields={[
        ...(claim
          ? []
          : [
              {
                name: "policy",
                label: t("Policy"),
                type: "select" as const,
                required: true,
                options: policies
                  .filter((row) => row.status === "active")
                  .map((row) => ({
                    value: row.id,
                    label: `${row.payer.name}, ${row.member_number}`,
                  })),
              },
            ]),
        {
          name: "preauthorization",
          label: t("Approved pre-authorisation"),
          type: "select",
          options: [
            { value: NONE, label: t("None") },
            ...(preauths.data?.results ?? [])
              .filter(
                (row) =>
                  !row.parent && (!claim || row.policy.id === claim.policy),
              )
              .map((row) => ({
                value: row.id,
                label: `${row.procedure || row.diagnosis}, ${formatMoney(row.total_approved_amount)}`,
              })),
          ],
        },
        { name: "note", label: t("Note"), type: "textarea" },
      ]}
      initial={{
        policy: policies.find((row) => row.is_in_force)?.id ?? "",
        preauthorization: claim?.preauthorization?.id ?? NONE,
        note: claim?.note ?? "",
      }}
      onSubmit={async (values) => {
        if (!claim && !values.policy) throw new Error(t("Choose a policy"));
        if (!chosen.length) throw new Error(t("Choose at least one invoice"));
        if (chosen.some((line) => !isAmount(amounts[line.id])))
          throw new Error(t("Enter an amount for every chosen invoice"));
        const result = await save.mutateAsync({
          method: claim ? "PATCH" : "POST",
          body: {
            ...(!claim && { policy: values.policy }),
            preauthorization:
              values.preauthorization === NONE ? null : values.preauthorization,
            note: values.note.trim() || null,
            items: chosen.map((line) => ({
              invoice: line.id,
              claimed_amount: amounts[line.id].trim(),
            })),
          },
        });
        if (!claim)
          await navigate({
            to: `/facility/${facilityId}/insurance/claims/${result.id}`,
          });
      }}
    >
      {invoices.error ? (
        <LoadError error={invoices.error} retry={() => invoices.refetch()} />
      ) : !invoices.data ? (
        <Loading />
      ) : lines.length === 0 ? (
        <p>
          {t(
            "This patient has no issued, unpaid and unlocked invoices to claim.",
          )}
        </p>
      ) : (
        <fieldset className="flex min-w-0 flex-col gap-2">
          <legend className="pb-2 font-medium">{t("Invoices")}</legend>
          {lines.map((line) => {
            const checked = line.id in amounts;
            const name = line.number || line.id.slice(0, 8);
            return (
              <div
                key={line.id}
                className="grid items-center gap-2 rounded-md border p-3 sm:grid-cols-2"
              >
                <label className="flex min-h-11 items-center gap-3">
                  <input
                    type="checkbox"
                    className="size-5 accent-primary"
                    checked={checked}
                    disabled={!checked && !!account && account !== line.account}
                    onChange={() => toggle(line)}
                  />
                  <span className="min-w-0 wrap-anywhere">
                    <span className="block font-medium">{name}</span>
                    <span className="block text-muted-foreground tabular-nums">
                      {[
                        line.accountName,
                        t("Total {{amount}}", {
                          amount: formatMoney(line.total),
                        }),
                        line.due &&
                          t("Unpaid {{amount}}", {
                            amount: formatMoney(line.due),
                          }),
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  </span>
                </label>
                {checked && (
                  <Input
                    aria-label={t("Amount to claim on {{invoice}}", {
                      invoice: name,
                    })}
                    inputMode="decimal"
                    className="text-right tabular-nums"
                    value={amounts[line.id]}
                    onChange={(event) =>
                      setAmounts({ ...amounts, [line.id]: event.target.value })
                    }
                  />
                )}
              </div>
            );
          })}
          <p className="text-right font-medium tabular-nums">
            {t("Total to claim: {{amount}}", { amount: formatMoney(total) })}
          </p>
        </fieldset>
      )}
    </ActionDialog>
  );
}
