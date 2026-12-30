import { useState } from "react";
import { toast } from "sonner";

import { Choice, ErrorState, Labelled, Loading, Tick } from "@/components/Common";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { payrollPath } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useApi, usePayroll, useT, useWrite } from "@/lib/payroll";
import type { PayPerson, StaffDetails as Details } from "@/types";

/** Bank account, PF and ESI numbers, and this tax year. Private. */
export function StaffDetails({
  person,
  onClose,
}: {
  person: PayPerson;
  onClose: () => void;
}) {
  const t = useT();
  const { facilityId } = usePayroll();
  const [part, setPart] = useState<"numbers" | "tax">("numbers");
  const list = useApi<Details>(payrollPath(facilityId, `details/${person.id}/`));
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{person.name}</DialogTitle>
          <DialogDescription>
            {t("Private. Only people who manage pay can see this.")}
          </DialogDescription>
        </DialogHeader>
        <div role="group" aria-label={t("View")} className="flex gap-2">
          {(["numbers", "tax"] as const).map((key) => (
            <Button
              key={key}
              size="sm"
              variant={part === key ? "default" : "outline"}
              aria-pressed={part === key}
              onClick={() => setPart(key)}
            >
              {key === "tax" ? t("Income tax this year") : t("Bank, PF and ESI")}
            </Button>
          ))}
        </div>
        {list.error ? (
          <ErrorState error={list.error} retry={() => void list.refetch()} />
        ) : !list.data ? (
          <Loading />
        ) : part === "numbers" ? (
          <Numbers data={list.data} onClose={onClose} />
        ) : (
          <Tax data={list.data} onClose={onClose} />
        )}
      </DialogContent>
    </Dialog>
  );
}

function Changes({ data }: { data: Details }) {
  const t = useT();
  if (!data.changes.length) return null;
  return (
    <ul className="text-sm text-muted-foreground">
      {data.changes.map((change) => (
        <li key={`${change.at}-${change.what.join()}`}>
          {t("Changed by {{name}}, {{date}}", {
            name: change.by,
            date: formatDateTime(change.at),
          })}
        </li>
      ))}
    </ul>
  );
}

function Numbers({ data, onClose }: { data: Details; onClose: () => void }) {
  const t = useT();
  const [draft, setDraft] = useState(data.details);
  const save = useWrite(
    (body: object) => ({ path: `details/${data.user.id}/`, method: "PUT", body }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  const set = (change: Partial<typeof draft>) => setDraft({ ...draft, ...change });
  const field = (key: "pan" | "uan" | "esi_number" | "bank_account" | "ifsc" | "bank_holder", name: string, hint?: string) => (
    <Labelled text={name} hint={hint}>
      {(id) => (
        <Input
          id={id}
          autoComplete="off"
          value={draft[key]}
          onChange={(event) => set({ [key]: event.target.value })}
        />
      )}
    </Labelled>
  );
  return (
    <>
      <div className="flex max-h-[55vh] flex-col gap-4 overflow-y-auto p-1">
        <div className="grid gap-3 sm:grid-cols-2">
          {field("bank_account", t("Bank account number"))}
          {field("ifsc", t("IFSC"), t("On the cheque book, like ABCD0123456"))}
          {field("bank_holder", t("Name at the bank, if different"))}
          {field("pan", t("PAN"))}
          {field("uan", t("PF number (UAN)"), t("12 digits"))}
          {field("esi_number", t("ESI number"), t("10 digits"))}
        </div>
        <Tick text={t("In the provident fund (PF)")} checked={draft.pf} onChange={(pf) => set({ pf })} />
        {draft.pf && (
          <>
            <Tick
              text={t("Also in the PF pension scheme")}
              checked={draft.pension}
              onChange={(pension) => set({ pension })}
            />
            <Tick
              text={t("PF on all wages, not only up to the limit")}
              checked={draft.pf_full}
              onChange={(pf_full) => set({ pf_full })}
            />
          </>
        )}
        <Tick
          text={t("Has a disability (higher ESI limit)")}
          checked={draft.esi_disabled}
          onChange={(esi_disabled) => set({ esi_disabled })}
        />
        <Labelled text={t("Age, for the old tax rules")}>
          {(id) => (
            <Choice
              id={id}
              value={draft.age_group}
              onChange={(age_group) => set({ age_group })}
              options={{
                under_60: t("Under 60"),
                "60_to_79": t("60 to 79"),
                "80_up": t("80 or older"),
              }}
            />
          )}
        </Labelled>
        <Changes data={data} />
      </div>
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>
          {t("Go back")}
        </Button>
        <Button disabled={save.isPending} onClick={() => save.mutate(draft)}>
          {t("Save")}
        </Button>
      </DialogFooter>
    </>
  );
}

function Tax({ data, onClose }: { data: Details; onClose: () => void }) {
  const t = useT();
  const [draft, setDraft] = useState(data.tax);
  const save = useWrite(
    (body: object) => ({ path: `details/${data.user.id}/tax/`, body }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  const set = (change: Partial<typeof draft>) => setDraft({ ...draft, ...change });
  const amount = (
    key: "section_80c" | "other_deductions" | "other_income" | "other_tds" | "before_income" | "before_tds",
    name: string,
    hint?: string,
  ) => (
    <Labelled text={name} hint={hint}>
      {(id) => (
        <Input
          id={id}
          type="number"
          min={0}
          step="0.01"
          value={draft[key]}
          onChange={(event) => set({ [key]: event.target.value })}
        />
      )}
    </Labelled>
  );
  const heading = "text-base leading-6 font-semibold";
  return (
    <>
      <div className="flex max-h-[55vh] flex-col gap-4 overflow-y-auto p-1">
        <p className="text-sm">
          {t("April {{first}} to March {{last}}", { first: data.tax.year, last: data.tax.year + 1 })}
        </p>
        <Labelled text={t("Tax rules this person chose")}>
          {(id) => (
            <Choice
              id={id}
              value={draft.regime}
              onChange={(regime) => set({ regime })}
              options={{ new: t("New rules (usual)"), old: t("Old rules, with savings") }}
            />
          )}
        </Labelled>
        {draft.regime === "old" && (
          <div className="grid gap-3 sm:grid-cols-2">
            {amount("section_80c", t("Savings under 80C"), t("With their own PF. At most 1,50,000 counts."))}
            {amount("other_deductions", t("Other deductions"), t("House rent, health insurance, professional tax"))}
          </div>
        )}
        <h3 className={heading}>{t("Paid here earlier this year")}</h3>
        <p className="text-sm text-muted-foreground">
          {t("For months since April that are not final in this program. Take the amounts from your old pay register.")}
        </p>
        <Labelled text={t("Up to and with this month")}>
          {(id) => (
            <Input
              id={id}
              type="month"
              min={`${data.tax.year}-04`}
              max={`${data.tax.year + 1}-03`}
              value={draft.before_until}
              onChange={(event) => set({ before_until: event.target.value })}
            />
          )}
        </Labelled>
        <div className="grid gap-3 sm:grid-cols-2">
          {amount("before_income", t("Pay before deductions"))}
          {amount("before_tds", t("Income tax taken"))}
        </div>
        <h3 className={heading}>{t("From another employer this year")}</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          {amount("other_income", t("Pay there"))}
          {amount("other_tds", t("Income tax taken there"))}
        </div>
        <Labelled
          text={t("Fixed income tax each month (optional)")}
          hint={t("From your accountant. Used instead of the calculation.")}
        >
          {(id) => (
            <Input
              id={id}
              type="number"
              min={0}
              step="0.01"
              value={draft.fixed_tds ?? ""}
              onChange={(event) => set({ fixed_tds: event.target.value || null })}
            />
          )}
        </Labelled>
        <Changes data={data} />
      </div>
      <DialogFooter>
        <Button variant="outline" onClick={onClose}>
          {t("Go back")}
        </Button>
        <Button
          disabled={save.isPending}
          onClick={() =>
            save.mutate(
              Object.fromEntries(
                Object.entries(draft).map(([key, value]) => [
                  key,
                  value === "" && key !== "before_until" ? "0" : value,
                ]),
              ),
            )
          }
        >
          {t("Save")}
        </Button>
      </DialogFooter>
    </>
  );
}
