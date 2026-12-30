import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MonetaryDisplay } from "@/components/ui/monetary-display";

import { RecordFallback } from "@/pages/Patient/records/RecordPage";
import billsApi, {
  type InsuranceProgress,
  type MyInsurance as MyInsuranceData,
} from "@/types/otp/billsApi";
import dayjs from "@/Utils/dayjs";
import mutate from "@/Utils/request/mutate";
import query from "@/Utils/request/query";

import { usePatientAuth } from "./usePatientAuth";

const MOST_BYTES = 5 * 1024 * 1024;
const OTHER = "other";
const RELATIONSHIPS = [
  "self",
  "spouse",
  "child",
  "parent",
  "parent_in_law",
  "sibling",
  "other",
] as const;
const COLORS = {
  new: "blue",
  accepted: "green",
  refused: "destructive",
  withdrawn: "secondary",
  submitted: "blue",
  queried: "blue",
  approved: "green",
  partially_approved: "green",
  partially_settled: "green",
  settled: "green",
  rejected: "destructive",
} as const;

export function MyInsurance({ patientId }: { patientId: string }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const { phoneNumber, enabled, options } = usePatientAuth();
  const [open, setOpen] = useState(false);
  const queryKey = ["patient_insurance", phoneNumber, patientId];
  const mine = useQuery({
    queryKey,
    queryFn: query(billsApi.myInsurance, {
      queryParams: { patient: patientId },
      ...options,
    }),
    enabled,
  });
  const refresh = () => client.invalidateQueries({ queryKey });
  const withdraw = useMutation({
    mutationFn: (id: string) =>
      mutate(billsApi.withdrawInsurance, {
        pathParams: { id },
        headers: options.headers,
      })({}),
    onSettled: refresh,
  });
  const data = mine.data;
  if (!data)
    return (
      <RecordFallback
        isLoading={!mine.isError}
        error={mine.error}
        onRetry={() => mine.refetch()}
        errorTitle={t("could_not_load_insurance")}
      />
    );
  if (open)
    return (
      <RequestForm
        patientId={patientId}
        hospitals={data.hospitals}
        onClose={(sent) => {
          setOpen(false);
          if (sent) void refresh();
        }}
      />
    );
  const button = data.hospitals.length > 0 && (
    <Button size="lg" onClick={() => setOpen(true)}>
      <ShieldCheck aria-hidden />
      {t("ask_for_insurance")}
    </Button>
  );
  const nothing =
    !data.requests.length && !data.approvals.length && !data.claims.length;
  if (nothing)
    return (
      <EmptyState
        className="rounded-xl border border-dashed bg-card"
        icon={<ShieldCheck className="size-6 text-muted-foreground" />}
        title={t("no_insurance")}
        description={
          data.hospitals.length
            ? t("no_insurance_description")
            : t("insurance_needs_visit")
        }
        action={button}
      />
    );
  return (
    <div className="space-y-6">
      {button}
      {data.requests.length > 0 && (
        <Group title={t("insurance_requests")}>
          {data.requests.map((row) => (
            <Row
              key={row.id}
              title={row.payer_name}
              text={`${row.hospital} · ${dayjs(row.sent_at).format("D MMM YYYY")}`}
              badge={
                <Badge variant={COLORS[row.status]}>
                  {t(`insurance_request_${row.status}`)}
                </Badge>
              }
            >
              {row.reply && (
                <p className="rounded-md bg-muted p-3 text-sm wrap-anywhere">
                  {t("hospital_says")}: {row.reply}
                </p>
              )}
              {row.status === "new" && (
                <Button
                  variant="outline"
                  size="sm"
                  disabled={withdraw.isPending}
                  onClick={() => withdraw.mutate(row.id)}
                >
                  {t("withdraw_request")}
                </Button>
              )}
            </Row>
          ))}
        </Group>
      )}
      {data.approvals.length > 0 && (
        <Group title={t("insurance_approvals")}>
          {data.approvals.map((row) => (
            <Progress key={row.id} row={row} />
          ))}
        </Group>
      )}
      {data.claims.length > 0 && (
        <Group title={t("insurance_claims")}>
          {data.claims.map((row) => (
            <Progress key={row.id} row={row} />
          ))}
        </Group>
      )}
    </div>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2.5">
      <h2 className="font-semibold">{title}</h2>
      <ul className="grid grid-cols-1 gap-2.5">{children}</ul>
    </section>
  );
}

function Row({
  title,
  text,
  badge,
  children,
}: {
  title: string;
  text: string;
  badge: ReactNode;
  children?: ReactNode;
}) {
  return (
    <li className="space-y-2 rounded-xl border bg-card p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold wrap-anywhere">{title}</p>
          <p className="text-sm text-muted-foreground">{text}</p>
        </div>
        {badge}
      </div>
      {children}
    </li>
  );
}

function Progress({ row }: { row: InsuranceProgress }) {
  const { t } = useTranslation();
  return (
    <Row
      title={row.payer_name}
      text={[
        row.hospital,
        row.sent_on && dayjs(row.sent_on).format("D MMM YYYY"),
      ]
        .filter(Boolean)
        .join(" · ")}
      badge={
        <Badge variant={COLORS[row.status]}>
          {t(`insurance_status_${row.status}`)}
        </Badge>
      }
    >
      <p className="text-sm">
        {t("insurance_asked")}: <MonetaryDisplay amount={row.asked} />
        {row.approved != null && (
          <>
            {" · "}
            {t("insurance_agreed")}:{" "}
            <MonetaryDisplay className="font-semibold" amount={row.approved} />
          </>
        )}
      </p>
    </Row>
  );
}

function Choice({
  id,
  value,
  onChange,
  options,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  return (
    <select
      id={id}
      value={value}
      onChange={(event) => onChange(event.target.value)}
      className="h-11 w-full rounded-md border border-input bg-background px-3 text-base"
    >
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

const readFile = (file: File) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });

function RequestForm({
  patientId,
  hospitals,
  onClose,
}: {
  patientId: string;
  hospitals: MyInsuranceData["hospitals"];
  onClose: (sent: boolean) => void;
}) {
  const { t } = useTranslation();
  const { options } = usePatientAuth();
  const firstPayer = (id: string) =>
    hospitals.find((row) => row.id === id)?.payers[0]?.id ?? OTHER;
  const [draft, setDraft] = useState({
    facility: hospitals[0].id,
    payer: firstPayer(hospitals[0].id),
    payer_name: "",
    member_number: "",
    policyholder_name: "",
    relationship: "self",
    valid_to: "",
    planned_on: "",
    reason: "",
    agreed: false,
  });
  const [card, setCard] = useState<File | null>(null);
  const set = (change: Partial<typeof draft>) =>
    setDraft((old) => ({ ...old, ...change }));
  const payers = hospitals.find((row) => row.id === draft.facility)?.payers;
  const send = useMutation({
    mutationFn: async () =>
      mutate(billsApi.sendInsurance, { headers: options.headers })({
        patient: patientId,
        facility: draft.facility,
        payer: draft.payer === OTHER ? null : draft.payer,
        payer_name: draft.payer === OTHER ? draft.payer_name : null,
        member_number: draft.member_number || null,
        policyholder_name: draft.policyholder_name || null,
        relationship: draft.relationship,
        valid_to: draft.valid_to || null,
        planned_on: draft.planned_on || null,
        reason: draft.reason || null,
        agreed: draft.agreed,
        card: card && (await readFile(card)),
      }),
    onSuccess: () => {
      toast.success(t("insurance_request_sent"));
      onClose(true);
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!draft.member_number.trim() && !card)
      toast.error(t("insurance_number_or_photo"));
    else if (card && card.size > MOST_BYTES)
      toast.error(t("insurance_photo_too_large"));
    else send.mutate();
  };
  const field = (
    name: keyof typeof draft,
    text: string,
    props: React.ComponentProps<typeof Input> = {},
  ) => (
    <div className="space-y-2">
      <Label htmlFor={`insurance-${name}`}>{text}</Label>
      <Input
        id={`insurance-${name}`}
        className="h-11"
        value={String(draft[name])}
        onChange={(event) => set({ [name]: event.target.value })}
        {...props}
      />
    </div>
  );
  return (
    <form
      onSubmit={submit}
      className="max-w-xl space-y-5 rounded-xl border bg-card p-4 md:p-6"
    >
      <div>
        <h2 className="text-lg font-semibold">{t("ask_for_insurance")}</h2>
        <p className="text-sm text-muted-foreground">
          {t("ask_for_insurance_help")}
        </p>
      </div>
      {hospitals.length > 1 && (
        <div className="space-y-2">
          <Label htmlFor="insurance-facility">{t("hospital")}</Label>
          <Choice
            id="insurance-facility"
            value={draft.facility}
            onChange={(facility) =>
              set({ facility, payer: firstPayer(facility) })
            }
            options={hospitals.map((row) => ({
              value: row.id,
              label: row.name,
            }))}
          />
        </div>
      )}
      <div className="space-y-2">
        <Label htmlFor="insurance-payer">{t("insurance_company")}</Label>
        <Choice
          id="insurance-payer"
          value={draft.payer}
          onChange={(payer) => set({ payer })}
          options={[
            ...(payers ?? []).map((row) => ({
              value: row.id,
              label: row.name,
            })),
            { value: OTHER, label: t("insurance_company_other") },
          ]}
        />
      </div>
      {draft.payer === OTHER &&
        field("payer_name", t("insurance_company_name"), {
          required: true,
          maxLength: 255,
        })}
      <div className="space-y-2">
        <Label htmlFor="insurance-card">{t("insurance_card_photo")}</Label>
        <Input
          id="insurance-card"
          type="file"
          accept="image/jpeg,image/png,application/pdf"
          onChange={(event) => setCard(event.target.files?.[0] ?? null)}
        />
      </div>
      {field("member_number", t("insurance_member_number"), { maxLength: 100 })}
      <div className="space-y-2">
        <Label htmlFor="insurance-relationship">
          {t("insurance_relationship")}
        </Label>
        <Choice
          id="insurance-relationship"
          value={draft.relationship}
          onChange={(relationship) => set({ relationship })}
          options={RELATIONSHIPS.map((value) => ({
            value,
            label: t(`insurance_relationship_${value}`),
          }))}
        />
      </div>
      {draft.relationship !== "self" &&
        field("policyholder_name", t("insurance_policyholder"), {
          maxLength: 255,
        })}
      {field("reason", t("insurance_reason"), { maxLength: 500 })}
      {field("planned_on", t("insurance_planned_on"), { type: "date" })}
      <label className="flex items-start gap-3 text-sm">
        <Checkbox
          className="mt-0.5"
          checked={draft.agreed}
          onCheckedChange={(agreed) => set({ agreed: agreed === true })}
        />
        {t("insurance_agree")}
      </label>
      <div className="flex flex-wrap gap-3">
        <Button
          type="submit"
          size="lg"
          disabled={!draft.agreed || send.isPending}
        >
          {t("send_to_hospital")}
        </Button>
        <Button
          type="button"
          size="lg"
          variant="outline"
          onClick={() => onClose(false)}
        >
          {t("cancel")}
        </Button>
      </div>
    </form>
  );
}
