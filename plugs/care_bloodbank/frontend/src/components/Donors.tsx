import { useDeferredValue, useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, Section } from "@/components/Common";
import { FormDialog, Nothing, Pick, TextField, Tick } from "@/components/Form";
import { ReceiveDialog } from "@/components/ReceiveDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { bloodbankPath } from "@/lib/api";
import { GROUPS, showGroup } from "@/lib/blood";
import { useApi, useBloodbank, useT, useWrite } from "@/lib/bloodbank";
import { formatDate } from "@/lib/format";
import type { Donor } from "@/types";

type Draft = Omit<Donor, "id" | "may_give" | "gives_from"> & { id?: string };
const NEW: Draft = {
  name: "",
  phone: "",
  sex: "",
  group: "",
  last_donation: null,
  deferred: false,
  deferred_until: null,
  deferral_reason: "",
};
const day = (value: string) => formatDate(`${value}T00:00`);

export function Donors() {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const [text, setText] = useState("");
  const search = useDeferredValue(text.trim());
  const [editing, setEditing] = useState<Draft | null>(null);
  const [giving, setGiving] = useState<Donor | null>(null);
  const donors = useApi<{ results: Donor[]; more: boolean }>(
    bloodbankPath(facilityId, `donors/?${new URLSearchParams({ search })}`),
  );
  return (
    <Section
      title={t("Donors")}
      actions={<Button onClick={() => setEditing(NEW)}>{t("Add a donor")}</Button>}
    >
      {!config.collects && (
        <p className="text-sm text-muted-foreground">
          {t("To record blood collected here, first enter the hospital's blood centre licence in Settings.")}
        </p>
      )}
      <Input
        type="search"
        className="max-w-72"
        aria-label={t("Search name or phone")}
        placeholder={t("Search name or phone")}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      {donors.error ? (
        <ErrorState error={donors.error} retry={() => void donors.refetch()} />
      ) : !donors.data ? (
        <Loading />
      ) : donors.data.results.length ? (
        <ul className="divide-y rounded-lg border bg-card">
          {donors.data.results.map((donor) => (
            <li key={donor.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
              <span className="min-w-48 grow">
                <b>{donor.name}</b>
                <span className="block text-muted-foreground">
                  {[
                    donor.phone,
                    donor.group && t("says group {{group}}", { group: showGroup(donor.group) }),
                    donor.last_donation && t("last gave on {{day}}", { day: day(donor.last_donation) }),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
                {donor.deferred && (
                  <span className="block text-muted-foreground">{donor.deferral_reason}</span>
                )}
              </span>
              {!donor.may_give && (
                <Badge variant="danger">
                  {donor.gives_from
                    ? t("May not give before {{day}}", { day: day(donor.gives_from) })
                    : t("May never give")}
                </Badge>
              )}
              <Button size="sm" variant="outline" onClick={() => setEditing(donor)}>
                {t("Change")}
              </Button>
              {config.collects && donor.may_give && (
                <Button size="sm" onClick={() => setGiving(donor)}>
                  {t("Record a donation")}
                </Button>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <Nothing>{t("No donors found.")}</Nothing>
      )}
      {donors.data?.more && (
        <p className="text-sm text-muted-foreground">
          {t("Only the first 200 are shown. Search to find others.")}
        </p>
      )}
      {editing && <DonorDialog donor={editing} onClose={() => setEditing(null)} />}
      {giving && <ReceiveDialog donor={giving} onClose={() => setGiving(null)} />}
    </Section>
  );
}

function DonorDialog({ donor, onClose }: { donor: Draft; onClose: () => void }) {
  const t = useT();
  const [draft, setDraft] = useState(donor);
  const set = (change: Partial<Draft>) => setDraft({ ...draft, ...change });
  const save = useWrite(
    ({ id, ...body }: Draft) => ({
      path: id ? `donors/${id}/` : "donors/",
      method: id ? "PUT" : "POST",
      body,
    }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  return (
    <FormDialog
      title={donor.id ? t("Change donor") : t("Add a donor")}
      action={t("Save")}
      ready={Boolean(
        draft.name.trim() &&
          draft.phone.trim() &&
          draft.sex &&
          (!draft.deferred || draft.deferral_reason.trim()),
      )}
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() => save.mutate(draft)}
    >
      <TextField text={t("Name")} value={draft.name} onChange={(name) => set({ name })} />
      <TextField text={t("Phone")} type="tel" value={draft.phone} onChange={(phone) => set({ phone })} most={20} />
      <Pick
        text={t("Sex")}
        hint={t("Men wait 90 days between donations of whole blood, women 120.")}
        value={draft.sex}
        onChange={(sex) => set({ sex })}
        options={{ female: t("Female"), male: t("Male"), other: t("Other") }}
      />
      <Pick
        text={t("Group, as the donor says (optional)")}
        hint={t("Every bag is still tested.")}
        value={draft.group}
        onChange={(group) => set({ group })}
        none={t("Not known")}
        options={Object.fromEntries(GROUPS.map((group) => [group, showGroup(group)]))}
      />
      <TextField
        text={t("Last donation (optional)")}
        type="date"
        value={draft.last_donation ?? ""}
        onChange={(value) => set({ last_donation: value || null })}
      />
      <Tick checked={draft.deferred} onChange={(deferred) => set({ deferred })}>
        {t("This person may not give blood now")}
      </Tick>
      {draft.deferred && (
        <>
          <TextField text={t("Why")} value={draft.deferral_reason} onChange={(deferral_reason) => set({ deferral_reason })} most={500} />
          <TextField
            text={t("May give again from (empty means never)")}
            type="date"
            value={draft.deferred_until ?? ""}
            onChange={(value) => set({ deferred_until: value || null })}
          />
        </>
      )}
    </FormDialog>
  );
}
