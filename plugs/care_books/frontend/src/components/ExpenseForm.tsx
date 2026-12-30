import { useState } from "react";

import { Choice, Labelled } from "@/components/Common";
import { Notice, RupeeInput, useSaved } from "@/components/Parts";
import { SupplierForm } from "@/components/Suppliers";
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
import { Textarea } from "@/components/ui/textarea";
import { booksPath } from "@/lib/api";
import { useApi, useBooks, useT, useWrite } from "@/lib/books";
import { day, money } from "@/lib/money";
import { METHODS } from "@/lib/names";
import type { ExpenseDetails, Item } from "@/types";

/** One that is no longer used may stay on an old expense. */
const withCurrent = (items: Item[], current?: Item | null) =>
  Object.fromEntries(
    [...items, ...(current ? [current] : [])].map((item) => [item.id, item.name]),
  );

/** Enters a new expense, or changes one with a reason. */
export function ExpenseForm({
  expense,
  onClose,
}: {
  expense?: ExpenseDetails;
  onClose: () => void;
}) {
  const t = useT();
  const { facilityId, config } = useBooks();
  const saved = useSaved();
  const [draft, setDraft] = useState({
    date: expense?.date ?? config.today,
    category: expense?.category.id ?? "",
    supplier: expense?.supplier?.id ?? "",
    amount: expense ? String(expense.amount) : "",
    tax_amount: String(expense?.tax_amount ?? ""),
    bill_number: expense?.bill_number ?? "",
    due_date: expense?.due_date ?? "",
    note: expense?.note ?? "",
    method: "",
    paid_on: config.today,
    reference: "",
    reason: "",
  });
  const [answered, setAnswered] = useState(false);
  const [notPaid, setNotPaid] = useState(false);
  const [checked, setChecked] = useState(draft.bill_number);
  const [adding, setAdding] = useState(false);
  const set = (change: Partial<typeof draft>) => setDraft({ ...draft, ...change });
  const query = new URLSearchParams({
    supplier: draft.supplier,
    bill_number: checked,
    ...(expense ? { but: expense.id } : {}),
  });
  const twin = useApi<{ found: { number: number; date: string; amount: number } | null }>(
    booksPath(facilityId, `expenses/duplicate/?${query}`),
    { enabled: Boolean(draft.supplier && checked.trim()) },
  );
  const same = draft.supplier && checked.trim() ? twin.data?.found : null;
  const save = useWrite(
    () => {
      const { method, paid_on, reference, reason, ...bill } = draft;
      const body = {
        ...bill,
        supplier: bill.supplier || null,
        tax_amount: bill.tax_amount || null,
        due_date: bill.due_date || null,
        duplicate_ok: Boolean(same) && answered,
      };
      return expense
        ? {
            path: `expenses/${expense.id}/`,
            method: "PUT",
            body: { ...body, reason, version: expense.version },
          }
        : {
            path: "expenses/",
            body: above || notPaid ? body : { ...body, method, paid_on, reference },
          };
    },
    (result) => {
      saved(result);
      onClose();
    },
  );
  const limit = config.approval_limit;
  const above = limit !== null && Number(draft.amount) > limit;
  const paidNow = !expense && !above && !notPaid;
  const ready =
    draft.date &&
    draft.category &&
    Number(draft.amount) > 0 &&
    (!same || answered) &&
    (expense ? draft.reason.trim() : !paidNow || (draft.method && draft.paid_on));
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {expense
              ? t("Change expense {{number}}", { number: `E-${expense.number}` })
              : t("Add an expense")}
          </DialogTitle>
          <DialogDescription>
            {t("Copy the amounts from the bill. The tax is never worked out for you.")}
          </DialogDescription>
        </DialogHeader>
        <div className="grid grid-cols-[repeat(auto-fill,minmax(12rem,1fr))] gap-3">
          <Labelled text={t("Bill date")}>
            {(id) => (
              <Input
                id={id}
                type="date"
                max={config.today}
                value={draft.date}
                onChange={(e) => set({ date: e.target.value })}
              />
            )}
          </Labelled>
          <Labelled text={t("Category")}>
            {(id) => (
              <Choice
                id={id}
                value={draft.category}
                onChange={(category) => set({ category })}
                options={withCurrent(config.categories, expense?.category)}
              />
            )}
          </Labelled>
          <Labelled text={t("Supplier")}>
            {(id) => (
              <Choice
                id={id}
                value={draft.supplier}
                onChange={(supplier) => {
                  set({ supplier });
                  setAnswered(false);
                }}
                none={t("No supplier")}
                options={withCurrent(config.suppliers, expense?.supplier)}
              />
            )}
          </Labelled>
          <div className="flex items-end">
            <Button variant="outline" size="sm" onClick={() => setAdding(true)}>
              {t("Add a supplier")}
            </Button>
          </div>
          <Labelled text={t("Whole amount, with tax")}>
            {(id) => (
              <RupeeInput
                id={id}
                value={draft.amount}
                onChange={(e) => set({ amount: e.target.value })}
              />
            )}
          </Labelled>
          <Labelled text={t("Tax in it, if the bill shows it")}>
            {(id) => (
              <RupeeInput
                id={id}
                value={draft.tax_amount}
                onChange={(e) => set({ tax_amount: e.target.value })}
              />
            )}
          </Labelled>
          <Labelled text={t("Bill number")}>
            {(id) => (
              <Input
                id={id}
                maxLength={60}
                value={draft.bill_number}
                onChange={(e) => set({ bill_number: e.target.value })}
                onBlur={() => {
                  setChecked(draft.bill_number);
                  if (checked !== draft.bill_number) setAnswered(false);
                }}
              />
            )}
          </Labelled>
        </div>
        {same && (
          <Notice>
            <p>
              {t("This supplier's bill is already here as {{number}}: {{amount}} on {{day}}.", {
                number: `E-${same.number}`,
                amount: money(same.amount),
                day: day(same.date),
              })}
            </p>
            <label className="mt-2 flex items-center gap-2">
              <input
                type="checkbox"
                className="size-4 accent-primary-700"
                checked={answered}
                onChange={(e) => setAnswered(e.target.checked)}
              />
              {t("This is a different bill")}
            </label>
          </Notice>
        )}
        {above && (
          <Notice>
            {t("This is above {{limit}}, so a second person must approve it. Enter the payment after that.", {
              limit: money(limit),
            })}
          </Notice>
        )}
        {!expense && !above && (
          <Labelled text={t("How was it paid?")}>
            {(id) => (
              <Choice
                id={id}
                value={notPaid ? "none" : draft.method}
                onChange={(method) => {
                  setNotPaid(method === "none");
                  set({ method: method === "none" ? "" : method });
                }}
                options={{
                  ...Object.fromEntries(
                    Object.entries(METHODS).map(([key, name]) => [key, t(name)]),
                  ),
                  none: t("Not paid yet"),
                }}
              />
            )}
          </Labelled>
        )}
        {paidNow && draft.method && (
          <div className="grid grid-cols-[repeat(auto-fill,minmax(12rem,1fr))] gap-3">
            <Labelled text={t("Paid on")}>
              {(id) => (
                <Input
                  id={id}
                  type="date"
                  max={config.today}
                  value={draft.paid_on}
                  onChange={(e) => set({ paid_on: e.target.value })}
                />
              )}
            </Labelled>
            {draft.method !== "cash" && (
              <Labelled text={t("Payment reference, if any")}>
                {(id) => (
                  <Input
                    id={id}
                    maxLength={100}
                    value={draft.reference}
                    onChange={(e) => set({ reference: e.target.value })}
                  />
                )}
              </Labelled>
            )}
          </div>
        )}
        {!paidNow && (
          <Labelled text={t("Pay by, if the bill says so")}>
            {(id) => (
              <Input
                id={id}
                type="date"
                min={draft.date}
                value={draft.due_date}
                onChange={(e) => set({ due_date: e.target.value })}
              />
            )}
          </Labelled>
        )}
        <Labelled text={t("Note")}>
          {(id) => (
            <Textarea
              id={id}
              maxLength={500}
              value={draft.note}
              onChange={(e) => set({ note: e.target.value })}
            />
          )}
        </Labelled>
        {expense && (
          <Labelled
            text={t("Why is it changed?")}
            hint={t("The old values stay in the history.")}
          >
            {(id) => (
              <Input
                id={id}
                maxLength={500}
                value={draft.reason}
                onChange={(e) => set({ reason: e.target.value })}
              />
            )}
          </Labelled>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={!ready || save.isPending || twin.isFetching}
            onClick={() => save.mutate(undefined)}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
        {adding && (
          <SupplierForm
            onClose={() => setAdding(false)}
            onSaved={(supplier) => set({ supplier })}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
