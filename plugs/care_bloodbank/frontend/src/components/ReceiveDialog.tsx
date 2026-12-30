import { useState } from "react";
import { toast } from "sonner";

import { FormDialog, GroupPick, Pick, TextField } from "@/components/Form";
import { Button } from "@/components/ui/button";
import { bloodbankPath } from "@/lib/api";
import { COMPONENTS } from "@/lib/blood";
import { useApi, useBloodbank, useT, useWrite } from "@/lib/bloodbank";
import type { Donor } from "@/types";

interface Bag {
  bag_number: string;
  component: string;
  volume_ml: string;
  expires_at: string;
  storage: string;
}
const EMPTY: Bag = {
  bag_number: "",
  component: "",
  volume_ml: "",
  expires_at: "",
  storage: "",
};
const iso = (local: string) => new Date(local).toISOString();

/** One donation and the bags made from it. Every date comes from the label. */
export function ReceiveDialog({ donor, onClose }: { donor?: Donor; onClose: () => void }) {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const [source, setSource] = useState<string>(donor ? "own" : "centre");
  const [form, setForm] = useState({
    number: "",
    source_name: "",
    licence: "",
    reference: "",
    donor: donor?.id ?? "",
    collected_at: "",
    group: "",
  });
  const [bags, setBags] = useState([EMPTY]);
  const own = source === "own";
  const donors = useApi<{ results: Donor[] }>(bloodbankPath(facilityId, "donors/"), {
    enabled: own && !donor,
  });
  const save = useWrite(
    (body: object) => ({ path: "units/", body }),
    () => {
      toast.success(t("Saved. The bags wait until the tests are confirmed."));
      onClose();
    },
  );
  const set = (name: keyof typeof form) => (value: string) =>
    setForm({ ...form, [name]: value });
  const setBag = (index: number, change: Partial<Bag>) =>
    setBags(bags.map((bag, i) => (i === index ? { ...bag, ...change } : bag)));
  const ready =
    Boolean(form.number && form.collected_at && form.group) &&
    (own || Boolean(form.source_name && form.licence)) &&
    bags.every((bag) => bag.bag_number && bag.component && bag.volume_ml && bag.expires_at);
  return (
    <FormDialog
      title={t("Add bags")}
      text={t("Copy everything from the label on the bag. One form is for one donation, with all the bags made from it.")}
      action={t("Save, wait for tests")}
      ready={ready}
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() =>
        save.mutate({
          ...form,
          source,
          donor: own && form.donor ? form.donor : null,
          collected_at: iso(form.collected_at),
          bags: bags.map((bag) => ({
            ...bag,
            volume_ml: Number(bag.volume_ml),
            expires_at: iso(bag.expires_at),
          })),
        })
      }
    >
      {config.collects && !donor && (
        <Pick
          text={t("Where the blood comes from")}
          value={source}
          onChange={setSource}
          options={{
            centre: t("A licensed blood centre"),
            own: t("Collected in this hospital"),
          }}
        />
      )}
      {own ? (
        donor ? (
          <p className="text-sm font-medium">{t("Donor: {{name}}", { name: donor.name })}</p>
        ) : (
          <Pick
            text={t("Donor (optional)")}
            value={form.donor}
            onChange={set("donor")}
            none={t("Not in the list")}
            options={Object.fromEntries(
              (donors.data?.results ?? [])
                .filter((row) => row.may_give)
                .map((row) => [row.id, `${row.name}, ${row.phone}`]),
            )}
          />
        )
      ) : (
        <>
          <TextField text={t("Name of the blood centre")} value={form.source_name} onChange={set("source_name")} />
          <TextField text={t("Its licence number")} value={form.licence} onChange={set("licence")} most={100} />
          <TextField text={t("Bill or delivery number (optional)")} value={form.reference} onChange={set("reference")} />
        </>
      )}
      <TextField text={t("Donation number")} value={form.number} onChange={set("number")} most={40} />
      <TextField text={t("Collected on")} type="datetime-local" value={form.collected_at} onChange={set("collected_at")} />
      <GroupPick text={t("Blood group on the label")} value={form.group} onChange={set("group")} />
      {bags.map((bag, index) => (
        <fieldset key={index} className="flex flex-col gap-3 rounded-lg border p-3">
          <legend className="px-1 text-sm font-semibold">
            {t("Bag {{number}}", { number: index + 1 })}
          </legend>
          <TextField text={t("Bag number")} value={bag.bag_number} most={40} onChange={(bag_number) => setBag(index, { bag_number })} />
          <Pick
            text={t("Kind")}
            value={bag.component}
            onChange={(component) => setBag(index, { component })}
            options={Object.fromEntries(
              Object.entries(COMPONENTS).map(([key, name]) => [key, t(name)]),
            )}
          />
          <TextField text={t("Volume in ml")} type="number" min={1} max={1000} value={bag.volume_ml} onChange={(volume_ml) => setBag(index, { volume_ml })} />
          <TextField
            text={t("Expires on")}
            hint={t("If the label shows only a date, use 11:59 PM of that day.")}
            type="datetime-local"
            value={bag.expires_at}
            onChange={(expires_at) => setBag(index, { expires_at })}
          />
          <TextField text={t("Storage place (optional)")} value={bag.storage} most={100} onChange={(storage) => setBag(index, { storage })} />
          {bags.length > 1 && (
            <Button type="button" size="sm" variant="outline" className="self-start" onClick={() => setBags(bags.filter((_, i) => i !== index))}>
              {t("Remove this bag")}
            </Button>
          )}
        </fieldset>
      ))}
      {bags.length < 6 && (
        <Button type="button" variant="outline" className="self-start" onClick={() => setBags([...bags, EMPTY])}>
          {t("Another bag of the same donation")}
        </Button>
      )}
    </FormDialog>
  );
}
