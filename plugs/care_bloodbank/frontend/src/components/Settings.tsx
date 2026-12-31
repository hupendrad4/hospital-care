import { useState } from "react";
import { toast } from "sonner";

import { Choice, ErrorState, Loading, Section } from "@/components/Common";
import { Pick, TextField, Warnings } from "@/components/Form";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { bloodbankPath } from "@/lib/api";
import { COMPONENTS, GROUPS, showGroup } from "@/lib/blood";
import { useApi, useBloodbank, useT, useWrite } from "@/lib/bloodbank";
import type { Settings as Values, SettingsPage } from "@/types";

/** Shown to everyone who sets this up. It must never be removed. */
function Notice() {
  const t = useT();
  return (
    <Warnings
      title={t("Before real use")}
      items={[
        t("A qualified blood bank officer must read and approve the rules of this program before it is used for real patients."),
        t("This program is not a licence to run a blood centre or a storage centre."),
        t("It does not replace the paper forms, labels and registers that the law requires. Keep them."),
        t("It does not check the special rules for newborns, or antibodies other than through the cross-match result you enter."),
      ]}
    />
  );
}

export function Settings() {
  const { facilityId } = useBloodbank();
  const page = useApi<SettingsPage>(bloodbankPath(facilityId, "settings/"));
  return (
    <>
      <Notice />
      {page.error ? (
        <ErrorState error={page.error} retry={() => void page.refetch()} />
      ) : !page.data ? (
        <Loading />
      ) : (
        <SettingsForm key={JSON.stringify(page.data)} page={page.data} />
      )}
    </>
  );
}

function SettingsForm({ page }: { page: SettingsPage }) {
  const t = useT();
  const { mandatory_tests, most, definitions, ...saved } = page;
  const [draft, setDraft] = useState<Values>(saved);
  const [extra, setExtra] = useState(saved.extra_tests.join("\n"));
  const set = (change: Partial<Values>) => setDraft({ ...draft, ...change });
  const save = useWrite(
    (body: Values) => ({ path: "settings/", body }),
    () => toast.success(t("Saved")),
  );
  const least = (component: string, group: string) =>
    draft.low_levels[component]?.[group] || "";
  return (
    <form
      className="flex flex-col gap-6"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate({
          ...draft,
          extra_tests: extra
            .split("\n")
            .map((line) => line.trim())
            .filter(Boolean),
        });
      }}
    >
      <Section title={t("Tests before a bag may be used")}>
        <p className="text-sm">
          {t("Always needed, by the Drugs Rules, 1945 and the national blood standards: {{list}}. These cannot be switched off.", {
            list: mandatory_tests.join(", "),
          })}
        </p>
        <div className="max-w-xl">
          <TextField
            text={t("More tests this hospital wants, one on each line (optional)")}
            long
            most={600}
            value={extra}
            onChange={setExtra}
          />
        </div>
      </Section>
      <Section title={t("Rules")}>
        <div className="flex max-w-xl flex-col gap-4">
          <TextField
            text={t("Hours a cross-match is good for, from taking the sample")}
            hint={t("At most {{hours}}. The national standards name both 48 and 72 hours, so 48 is the safer choice.", {
              hours: most.crossmatch_hours,
            })}
            type="number"
            min={1}
            max={most.crossmatch_hours}
            value={String(draft.crossmatch_hours)}
            onChange={(value) => set({ crossmatch_hours: Number(value) })}
          />
          <TextField
            text={t("Minutes in which an unused bag may come back to stock")}
            hint={t("At most {{minutes}}, from the national standards.", {
              minutes: most.return_minutes,
            })}
            type="number"
            min={1}
            max={most.return_minutes}
            value={String(draft.return_minutes)}
            onChange={(value) => set({ return_minutes: Number(value) })}
          />
          <Pick
            text={t("Platelets of a group that does not match")}
            hint={t("For red cells, whole blood and plasma a dangerous group is always refused.")}
            value={draft.strict_platelets ? "refuse" : "warn"}
            onChange={(value) => set({ strict_platelets: value !== "warn" })}
            options={{ refuse: t("Refuse"), warn: t("Allow with a warning") }}
          />
          <TextField
            text={t("Show bags as expiring soon this many days before")}
            type="number"
            min={1}
            max={60}
            value={String(draft.expiring_days)}
            onChange={(value) => set({ expiring_days: Number(value) })}
          />
          <TextField
            text={t("This hospital's own blood centre licence number")}
            hint={t("Only if the hospital is licensed to collect blood. Leave empty if all bags come from another blood centre.")}
            value={draft.licence}
            onChange={(licence) => set({ licence })}
            most={100}
          />
        </div>
      </Section>
      <Section title={t("Fewest bags to have ready")}>
        <p className="text-sm text-muted-foreground">
          {t("The stock page warns when there are fewer. Empty means no warning.")}
        </p>
        <div className="overflow-x-auto rounded-lg border bg-card">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b">
                <th scope="col" className="p-2 text-left font-medium">
                  {t("Kind")}
                </th>
                {GROUPS.map((group) => (
                  <th key={group} scope="col" className="p-2 text-left font-semibold whitespace-nowrap">
                    {showGroup(group)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(COMPONENTS).map(([component, name]) => (
                <tr key={component} className="border-b last:border-b-0">
                  <th scope="row" className="p-2 text-left font-medium whitespace-nowrap">
                    {t(name)}
                  </th>
                  {GROUPS.map((group) => (
                    <td key={group} className="p-1">
                      <Input
                        type="number"
                        min={0}
                        max={999}
                        className="w-16"
                        aria-label={`${t(name)}, ${showGroup(group)}`}
                        value={least(component, group)}
                        onChange={(event) =>
                          set({
                            low_levels: {
                              ...draft.low_levels,
                              [component]: {
                                ...draft.low_levels[component],
                                [group]: Number(event.target.value),
                              },
                            },
                          })
                        }
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>
      <Section title={t("Prices")}>
        <p className="text-sm text-muted-foreground">
          {t("Added to the patient's bill when a bag is given out, and taken off if it comes back unused before the final bill. Add prices and change amounts in Settings, Rate list.")}
        </p>
        <div className="flex max-w-xl flex-col gap-3">
          {Object.entries(COMPONENTS).map(([component, name]) => (
            <div key={component} className="flex flex-wrap items-center gap-3 text-sm">
              <span className="w-40 font-medium">{t(name)}</span>
              <div className="min-w-48 grow">
                <Choice
                  label={t("Price of {{kind}}", { kind: t(name) })}
                  value={draft.prices[component] ?? ""}
                  onChange={(id) =>
                    set({ prices: { ...draft.prices, [component]: id || null } })
                  }
                  none={t("No charge")}
                  options={Object.fromEntries(definitions.map((d) => [d.id, d.title]))}
                />
              </div>
            </div>
          ))}
        </div>
      </Section>
      <Button type="submit" className="self-start" disabled={save.isPending}>
        {t("Save settings")}
      </Button>
    </form>
  );
}
