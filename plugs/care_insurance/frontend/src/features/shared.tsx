import { ActionDialog } from "../components/ActionDialog";
import { useInsuranceMutation, useT } from "../context";
import { todayInput } from "../lib/dates";

/** An action that needs only one written explanation. */
export function NoteAction({
  path,
  title,
  field,
  label,
  destructive,
}: {
  path: string;
  title: string;
  field: "note" | "reason" | "reply";
  label: string;
  destructive?: boolean;
}) {
  const save = useInsuranceMutation(path);
  return (
    <ActionDialog
      trigger={title}
      title={title}
      submitLabel={title}
      destructive={destructive}
      fields={[{ name: field, label, type: "textarea", required: true }]}
      onSubmit={(values) =>
        save.mutateAsync({ body: { [field]: values[field] } })
      }
    />
  );
}

export function SubmitAction({ path }: { path: string }) {
  const t = useT();
  const save = useInsuranceMutation(`${path}submit/`);
  return (
    <ActionDialog
      trigger={t("Mark as submitted")}
      title={t("Mark as submitted")}
      description={t(
        "Do this after sending the request to the payer yourself. This system does not send anything. The figures cannot be edited afterwards.",
      )}
      submitLabel={t("Mark as submitted")}
      variant="primary"
      fields={[
        {
          name: "submitted_on",
          label: t("Date sent"),
          type: "date",
          required: true,
          max: todayInput(),
        },
        { name: "payer_reference", label: t("Payer's reference") },
        { name: "note", label: t("Note"), type: "textarea" },
      ]}
      initial={{ submitted_on: todayInput() }}
      onSubmit={(values) =>
        save.mutateAsync({
          body: {
            submitted_on: values.submitted_on,
            payer_reference: values.payer_reference?.trim() || null,
            note: values.note?.trim() || null,
          },
        })
      }
    />
  );
}
