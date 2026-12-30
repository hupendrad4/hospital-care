import { useCallback, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { withQuery } from "../api/client";
import type { Page, Payer } from "../api/types";
import {
  ActionDialog,
  toBody,
  type FieldSpec,
} from "../components/ActionDialog";
import { LoadError, Loading, Nothing, PageFrame } from "../components/Common";
import { SearchBox } from "../components/Filters";
import { InsuranceNav } from "../components/InsuranceNav";
import { PAGE_SIZE, Pager, Rows } from "../components/Worklist";
import {
  useInsurance,
  useInsuranceMutation,
  useInsuranceQuery,
  useT,
} from "../context";
import { label, PAYER_TYPES } from "../lib/labels";

function PayerDialog({ payer }: { payer?: Payer }) {
  const t = useT();
  const save = useInsuranceMutation(payer ? `payer/${payer.id}/` : "payer/");
  const fields: FieldSpec[] = [
    { name: "name", label: t("Name"), required: true },
    ...(payer
      ? []
      : [
          {
            name: "payer_type",
            label: t("Type"),
            type: "select" as const,
            required: true,
            hint: t(
              "A TPA (third-party administrator) handles claims for an insurer. Add the insurer separately.",
            ),
            options: PAYER_TYPES.map((value) => ({
              value,
              label: t(label(value)),
            })),
          },
        ]),
    { name: "code", label: t("Code") },
    { name: "contact_name", label: t("Contact person") },
    { name: "phone_number", label: t("Phone"), type: "tel" },
    { name: "email", label: t("Email"), type: "email" },
    { name: "address", label: t("Address"), type: "textarea" },
    { name: "note", label: t("Note"), type: "textarea" },
    ...(payer
      ? [
          {
            name: "is_active",
            label: t("In use"),
            type: "select" as const,
            hint: t("New policies cannot use a payer that is not in use."),
            options: [
              { value: "true", label: t("Yes") },
              { value: "false", label: t("No") },
            ],
          },
        ]
      : []),
  ];
  return (
    <ActionDialog
      trigger={payer ? t("Edit") : t("Add payer")}
      title={payer ? t("Edit payer") : t("Add payer")}
      variant={payer ? "ghost" : "primary"}
      fields={fields}
      initial={
        payer
          ? {
              name: payer.name,
              code: payer.code ?? "",
              contact_name: payer.contact_name ?? "",
              phone_number: payer.phone_number ?? "",
              email: payer.email ?? "",
              address: payer.address ?? "",
              note: payer.note ?? "",
              is_active: String(payer.is_active),
            }
          : { payer_type: "insurer" }
      }
      onSubmit={({ is_active, ...values }) =>
        save.mutateAsync({
          method: payer ? "PATCH" : "POST",
          body: {
            ...toBody(values),
            ...(payer && { is_active: is_active === "true" }),
          },
        })
      }
    />
  );
}

export function PayersPage() {
  const t = useT();
  const { can } = useInsurance();
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const onSearch = useCallback((value: string) => {
    setSearch(value);
    setOffset(0);
  }, []);
  const query = useInsuranceQuery<Page<Payer>>(
    withQuery("payer/", {
      search_text: search,
      offset,
      limit: PAGE_SIZE,
      ordering: "name",
    }),
  );
  return (
    <PageFrame
      title={t("Insurance")}
      actions={can.manage_payers && <PayerDialog />}
    >
      <InsuranceNav current="payers" />
      <SearchBox label={t("Search payers")} onChange={onSearch} />
      {query.error ? (
        <LoadError error={query.error} retry={() => query.refetch()} />
      ) : !query.data ? (
        <Loading />
      ) : query.data.count === 0 ? (
        <Nothing
          title={t("No payers found")}
          text={t(
            "Add the insurers, TPAs, government schemes and companies that pay for your patients.",
          )}
        />
      ) : (
        <>
          <Rows
            rows={query.data.results}
            columns={[
              { label: t("Name"), cell: (row) => row.name },
              { label: t("Type"), cell: (row) => t(label(row.payer_type)) },
              { label: t("Code"), cell: (row) => row.code ?? "-" },
              {
                label: t("Contact"),
                cell: (row) =>
                  [row.contact_name, row.phone_number, row.email]
                    .filter(Boolean)
                    .join(", ") || "-",
              },
              {
                label: t("Status"),
                cell: (row) => (
                  <Badge
                    variant={row.is_active ? "green" : "secondary"}
                    size="sm"
                  >
                    {row.is_active ? t("In use") : t("Not in use")}
                  </Badge>
                ),
              },
              ...(can.manage_payers
                ? [
                    {
                      label: t("Actions"),
                      cell: (row: Payer) => (
                        <PayerDialog key={row.id} payer={row} />
                      ),
                    },
                  ]
                : []),
            ]}
          />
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
