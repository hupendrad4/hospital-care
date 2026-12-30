import { useState } from "react";
import { toast } from "sonner";

import { Answer, FormDialog, Pick, TextField } from "@/components/Form";
import { bloodbankPath } from "@/lib/api";
import { COMPONENTS, URGENCY } from "@/lib/blood";
import { useApi, useBloodbank, useT, useWrite } from "@/lib/bloodbank";
import type { People } from "@/types";

export function RequestDialog({ encounter, onClose }: { encounter: string; onClose: () => void }) {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const people = useApi<People>(bloodbankPath(facilityId, "people/"));
  const doctors = people.data?.doctors ?? [];
  const [form, setForm] = useState({
    component: "",
    units: "1",
    urgency: "",
    needed_by: "",
    reason: "",
    consent_note: "",
    doctor: "",
  });
  const [consent, setConsent] = useState<"yes" | "no" | "">("");
  // A doctor who asks is almost always the doctor who orders.
  const doctor =
    form.doctor || (doctors.some((p) => p.id === config.user) ? config.user : "");
  const set = (name: keyof typeof form) => (value: string) =>
    setForm({ ...form, [name]: value });
  const save = useWrite(
    (body: object) => ({ path: "requests/", body }),
    () => {
      toast.success(t("Request sent to the blood bank"));
      onClose();
    },
  );
  const names = (list: Record<string, string>) =>
    Object.fromEntries(Object.entries(list).map(([key, name]) => [key, t(name)]));
  return (
    <FormDialog
      title={t("Ask for blood")}
      text={t("If a life is in danger, also phone the blood bank now.")}
      action={t("Send request")}
      ready={
        Boolean(
          form.component && form.units && form.urgency && form.needed_by && form.reason.trim() && doctor,
        ) &&
        (consent === "yes" || (consent === "no" && Boolean(form.consent_note.trim())))
      }
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() =>
        save.mutate({
          ...form,
          encounter,
          doctor,
          units: Number(form.units),
          needed_by: new Date(form.needed_by).toISOString(),
          consent: consent === "yes",
          consent_note: consent === "yes" ? "" : form.consent_note,
        })
      }
    >
      <Pick text={t("What is needed")} value={form.component} onChange={set("component")} options={names(COMPONENTS)} />
      <TextField text={t("How many bags")} type="number" min={1} max={20} value={form.units} onChange={set("units")} />
      <Pick
        text={t("How urgent")}
        value={form.urgency}
        onChange={set("urgency")}
        options={names(
          Object.fromEntries(Object.entries(URGENCY).map(([key, { name }]) => [key, name])),
        )}
      />
      <TextField text={t("Needed by")} type="datetime-local" value={form.needed_by} onChange={set("needed_by")} />
      <TextField text={t("Why it is needed")} hint={t("Such as the diagnosis and the latest haemoglobin or platelet count.")} long value={form.reason} onChange={set("reason")} most={1000} />
      <Pick
        text={t("Doctor who orders it")}
        value={doctor}
        onChange={set("doctor")}
        options={Object.fromEntries(doctors.map((p) => [p.id, p.name]))}
      />
      <Answer
        text={t("Did the patient or family agree in writing?")}
        value={consent}
        onChange={setConsent}
        options={{ yes: t("Yes"), no: t("Not possible") }}
      />
      {consent === "no" && (
        <TextField text={t("Why they could not be asked")} value={form.consent_note} onChange={set("consent_note")} most={500} />
      )}
    </FormDialog>
  );
}
