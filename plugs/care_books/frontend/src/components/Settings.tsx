import { useState } from "react";
import { toast } from "sonner";

import { Panel } from "@/components/Charts";
import { Choice, Labelled } from "@/components/Common";
import { Notice, RupeeInput } from "@/components/Parts";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useBooks, useT, useWrite } from "@/lib/books";
import { formatDateTime } from "@/lib/format";
import { ACCOUNTS } from "@/lib/names";

/** The same as PAYS in specs.py. */
const PAYS = [
  "equipment",
  "salaries_due",
  "pf_due",
  "esi_due",
  "pt_due",
  "tds_due",
  "staff_due",
  "gst_out",
];

export function Settings() {
  const t = useT();
  const { config } = useBooks();
  const [draft, setDraft] = useState({
    approval_limit: String(config.approval_limit ?? ""),
    cash_start: config.cash_start ?? "",
    opening_cash: String(config.opening_cash),
    upi_id: config.upi_id,
    upi_name: config.upi_name,
  });
  const set = (change: Partial<typeof draft>) => setDraft({ ...draft, ...change });
  const save = useWrite(
    () => ({
      path: "config/settings/",
      body: {
        approval_limit: draft.approval_limit === "" ? null : draft.approval_limit,
        cash_start: draft.cash_start || null,
        opening_cash: draft.opening_cash || 0,
        upi_id: draft.upi_id,
        upi_name: draft.upi_name,
      },
    }),
    () => toast.success(t("Saved")),
  );
  return (
    <>
      <Notice>
        {t("Full accounts and GST figures are worked out from the bills, payments and expenses in this program. It does not send returns to the government. Your accountant checks the figures and files them.")}
      </Notice>
      <Panel title={t("Approval, cash and UPI")}>
        <div className="grid grid-cols-[repeat(auto-fill,minmax(16rem,1fr))] gap-4">
          <Labelled
            text={t("A second person approves expenses above")}
            hint={t("In rupees. Empty means no approval is needed.")}
          >
            {(id) => (
              <RupeeInput
                id={id}
                value={draft.approval_limit}
                onChange={(e) => set({ approval_limit: e.target.value })}
              />
            )}
          </Labelled>
          <Labelled
            text={t("First day of the cash book")}
            hint={
              config.cash_started
                ? t("Fixed, because cash has been counted.")
                : t("Cash is followed from the start of this day.")
            }
          >
            {(id) => (
              <Input
                id={id}
                type="date"
                max={config.today}
                disabled={config.cash_started}
                value={draft.cash_start}
                onChange={(e) => set({ cash_start: e.target.value })}
              />
            )}
          </Labelled>
          <Labelled text={t("Cash in hand at the start of that day")}>
            {(id) => (
              <RupeeInput
                id={id}
                disabled={config.cash_started}
                value={draft.opening_cash}
                onChange={(e) => set({ opening_cash: e.target.value })}
              />
            )}
          </Labelled>
          <Labelled
            text={t("UPI ID of the hospital")}
            hint={t("Unpaid bills then show a QR code for this ID. Pay ₹1 to it from your own phone first, to check that it is right.")}
          >
            {(id) => (
              <Input
                id={id}
                maxLength={100}
                autoCapitalize="none"
                autoComplete="off"
                spellCheck={false}
                placeholder="hospital@bank"
                value={draft.upi_id}
                onChange={(e) => set({ upi_id: e.target.value })}
              />
            )}
          </Labelled>
          <Labelled
            text={t("Name shown to the patient when paying")}
            hint={t("Empty means the hospital's name.")}
          >
            {(id) => (
              <Input
                id={id}
                maxLength={60}
                value={draft.upi_name}
                onChange={(e) => set({ upi_name: e.target.value })}
              />
            )}
          </Labelled>
        </div>
        <Button
          className="mt-4"
          disabled={save.isPending}
          onClick={() => save.mutate(undefined)}
        >
          {t("Save")}
        </Button>
      </Panel>
      <Categories />
      <Changes />
    </>
  );
}

/** A limit lifted for one expense should be easy to notice. */
function Changes() {
  const t = useT();
  const { changes } = useBooks().config;
  if (!changes.length) return null;
  const names = {
    approval_limit: t("Approval above"),
    cash_start: t("First day of the cash book"),
    opening_cash: t("Cash in hand at the start"),
    upi_id: t("UPI ID of the hospital"),
    upi_name: t("Name shown to the patient when paying"),
  };
  return (
    <Panel title={t("Who changed these settings")}>
      <ul className="flex flex-col gap-2 text-sm">
        {changes.map((change) => (
          <li key={change.at}>
            {change.by} · {formatDateTime(change.at)}
            {(Object.keys(names) as (keyof typeof names)[])
              .filter((key) => change.from[key] !== change.to[key])
              .map((key) => (
                <span key={key} className="block text-muted-foreground">
                  {names[key]}: {change.from[key] || t("None")} →{" "}
                  {change.to[key] || t("None")}
                </span>
              ))}
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function Categories() {
  const t = useT();
  const { config } = useBooks();
  const { categories } = config;
  const [name, setName] = useState("");
  const change = useWrite(
    (body: { path: string; method?: string; body?: unknown }) => body,
    () => {
      toast.success(t("Saved"));
      setName("");
    },
  );
  return (
    <Panel
      title={t("Expense categories")}
      hint={t("A payment of salaries, PF or tax is not a cost again: the payslips already made the cost. Choose what it pays.")}
    >
      {!categories.some((row) => row.posts_to === "pf_due") && (
        <Button
          className="mb-3"
          variant="outline"
          disabled={change.isPending}
          onClick={() => change.mutate({ path: "categories/common/" })}
        >
          {categories.length
            ? t("Add salary, tax and equipment categories")
            : t("Start with common categories")}
        </Button>
      )}
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(18rem,1fr))] gap-3">
        {categories.map((category) => {
          const put = (body: object) =>
            change.mutate({
              path: `categories/${category.id}/`,
              method: "PUT",
              body: { name: category.name, ...body },
            });
          return (
            <li key={category.id} className="flex flex-col gap-2 rounded-lg border p-3">
              <div className="flex items-center gap-2">
                <Input
                  key={category.name}
                  aria-label={t("Name of category {{name}}", { name: category.name })}
                  maxLength={60}
                  defaultValue={category.name}
                  onBlur={(event) => {
                    const next = event.target.value.trim();
                    if (!next) event.target.value = category.name;
                    else if (next !== category.name) put({ name: next });
                  }}
                />
                <Button
                  size="sm"
                  variant="outline"
                  aria-label={t("Stop using {{name}}", { name: category.name })}
                  disabled={change.isPending}
                  onClick={() =>
                    change.mutate({
                      path: `categories/${category.id}/`,
                      method: "DELETE",
                    })
                  }
                >
                  {t("Remove")}
                </Button>
              </div>
              <Labelled text={t("In the accounts")}>
                {(id) => (
                  <Choice
                    id={id}
                    value={category.posts_to}
                    onChange={(posts_to) => put({ posts_to })}
                    none={t("A cost")}
                    options={Object.fromEntries(
                      PAYS.map((key) => [key, t(ACCOUNTS[key])]),
                    )}
                  />
                )}
              </Labelled>
              {config.gstin && (
                <Labelled text={t("GST on these bills")}>
                  {(id) => (
                    <Choice
                      id={id}
                      value={category.gst_credit}
                      onChange={(gst_credit) => put({ gst_credit })}
                      options={{
                        none: t("Not used"),
                        shared: t("Used for the taxed part of our bills"),
                        full: t("Used in full: only for what we sell with GST"),
                      }}
                    />
                  )}
                </Labelled>
              )}
            </li>
          );
        })}
      </ul>
      <form
        className="mt-4 flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (name.trim()) change.mutate({ path: "categories/", body: { name } });
        }}
      >
        <div className="max-w-72 min-w-48 grow">
          <Labelled text={t("New category")}>
            {(id) => (
              <Input
                id={id}
                maxLength={60}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            )}
          </Labelled>
        </div>
        <Button type="submit" disabled={!name.trim() || change.isPending}>
          {t("Add")}
        </Button>
      </form>
    </Panel>
  );
}
