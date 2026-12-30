import { useMutation } from "@tanstack/react-query";
import { useRef } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { request } from "../api/client";
import type { ClaimDetail, ClaimDocument } from "../api/types";
import { ActionDialog } from "../components/ActionDialog";
import { Section } from "../components/Common";
import { DocumentStatus } from "../components/DocumentStatus";
import { useInsurance, useInsuranceMutation, useT } from "../context";
import { DOCUMENT_TYPES, label } from "../lib/labels";

function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

function DocumentRow({
  claim,
  document,
  editable,
}: {
  claim: ClaimDetail;
  document: ClaimDocument;
  editable: boolean;
}) {
  const t = useT();
  const input = useRef<HTMLInputElement>(null);
  const update = useInsuranceMutation(`claim/${claim.id}/update_document/`);
  const name = document.title || t(label(document.document_type));
  const onError = (error: Error) => toast.error(error.message);

  const upload = useMutation({
    mutationFn: async (file: File) => {
      // CARE has no file type for claims, so the file is kept with the patient.
      const stored = await request<{ id: string }>(
        "/api/v1/files/upload-file/",
        {
          method: "POST",
          body: {
            original_name: file.name,
            name: `${claim.number} ${name}`,
            file_type: "patient",
            file_category: "unspecified",
            associating_id: claim.patient.id,
            file_data: await toBase64(file),
          },
        },
      );
      await update.mutateAsync({
        body: { document: document.id, status: "received", file: stored.id },
      });
    },
    onSuccess: () => toast.success(t("File uploaded")),
    onError,
  });
  const open = useMutation({
    mutationFn: async (fileId: string) => {
      const file = await request<{ read_signed_url: string | null }>(
        `/api/v1/files/${fileId}/?file_type=patient&associating_id=${claim.patient.id}`,
      );
      if (!file.read_signed_url) throw new Error(t("The file is not ready"));
      window.open(file.read_signed_url, "_blank", "noopener,noreferrer");
    },
    onError,
  });

  return (
    <li className="flex flex-col gap-3 p-3 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0">
        <p className="flex flex-wrap items-center gap-2 font-medium">
          {name}
          {document.required && (
            <Badge variant="outline" size="sm">
              {t("Required")}
            </Badge>
          )}
        </p>
        {document.note && (
          <p className="text-sm text-muted-foreground">{document.note}</p>
        )}
        {document.file && (
          <Button
            variant="link"
            size="sm"
            className="h-auto px-0"
            disabled={open.isPending}
            onClick={() => open.mutate(document.file!.id)}
          >
            {t("Open {{name}}", { name: document.file.name })}
          </Button>
        )}
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <DocumentStatus
          label={t("Status of {{name}}", { name })}
          value={document.status}
          hasFile={Boolean(document.file)}
          disabled={!editable || update.isPending}
          onChange={(status) =>
            update.mutate(
              { body: { document: document.id, status } },
              { onError },
            )
          }
        />
        {editable && (
          <>
            <input
              ref={input}
              type="file"
              hidden
              aria-label={t("File for {{name}}", { name })}
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (file) upload.mutate(file);
              }}
            />
            <Button
              variant="outline"
              disabled={upload.isPending}
              onClick={() => input.current?.click()}
            >
              {upload.isPending ? t("Uploading") : t("Upload")}
            </Button>
          </>
        )}
      </div>
    </li>
  );
}

export function Documents({ claim }: { claim: ClaimDetail }) {
  const t = useT();
  const { can } = useInsurance();
  const editable = can.write && claim.status !== "cancelled";
  const add = useInsuranceMutation(`claim/${claim.id}/add_document/`);
  return (
    <Section
      title={t("Document checklist")}
      actions={
        editable && (
          <ActionDialog
            trigger={t("Add document")}
            title={t("Add document")}
            fields={[
              {
                name: "document_type",
                label: t("Type"),
                type: "select",
                required: true,
                options: DOCUMENT_TYPES.map((value) => ({
                  value,
                  label: t(label(value)),
                })),
              },
              { name: "title", label: t("Title") },
              {
                name: "required",
                label: t("Required before submission"),
                type: "select",
                options: [
                  { value: "true", label: t("Yes") },
                  { value: "false", label: t("No") },
                ],
              },
            ]}
            initial={{ document_type: "other", required: "false" }}
            onSubmit={(values) =>
              add.mutateAsync({
                body: {
                  document_type: values.document_type,
                  title: values.title?.trim() || null,
                  required: values.required === "true",
                },
              })
            }
          />
        )
      }
    >
      <ul className="divide-y rounded-md border">
        {claim.documents.map((document) => (
          <DocumentRow
            key={document.id}
            claim={claim}
            document={document}
            editable={editable}
          />
        ))}
      </ul>
    </Section>
  );
}
