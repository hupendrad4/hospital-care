import { useState } from "react";

import { Choice, ErrorState, Labelled, Loading } from "@/components/Common";
import { ExpenseForm } from "@/components/ExpenseForm";
import { Notice, RupeeInput, StatusBadge, useSaved } from "@/components/Parts";
import { ReasonDialog } from "@/components/ReasonDialog";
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
import { booksPath } from "@/lib/api";
import { useApi, useBooks, useT, useWrite } from "@/lib/books";
import { formatDateTime } from "@/lib/format";
import { day, minus, money } from "@/lib/money";
import { ACTIONS, FIELDS, METHODS } from "@/lib/names";
import type { ExpenseDetails } from "@/types";

export function ExpenseView({ id, onClose }: { id: string; onClose: () => void }) {
  const t = useT();
  const { facilityId } = useBooks();
  const found = useApi<ExpenseDetails>(booksPath(facilityId, `expenses/${id}/`));
  const [changing, setChanging] = useState(false);
  if (changing && found.data)
    return <ExpenseForm expense={found.data} onClose={() => setChanging(false)} />;
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        {found.data ? (
          <Details expense={found.data} onChange={() => setChanging(true)} />
        ) : (
          <>
            <DialogHeader>
              <DialogTitle>{t("Expense")}</DialogTitle>
            </DialogHeader>
            {found.error ? <ErrorState error={found.error} /> : <Loading />}
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

function Details({
  expense,
  onChange,
}: {
  expense: ExpenseDetails;
  onChange: () => void;
}) {
  const t = useT();
  const can = useBooks().config.permissions;
  const saved = useSaved();
  const step = useWrite(
    ({ path, ...body }: { path: string } & Record<string, unknown>) => ({ path, body }),
    saved,
  );
  const base = `expenses/${expense.id}`;
  const left = minus(expense.amount, expense.paid);
  const waiting = expense.status === "waiting";
  const rows: [string, string | null][] = [
    [t("Bill date"), day(expense.date)],
    [t("Category"), expense.category.name],
    [t("Supplier"), expense.supplier?.name ?? null],
    [t("Bill number"), expense.bill_number],
    [t("Tax in it"), expense.tax_amount === null ? null : money(expense.tax_amount)],
    [t("Pay by"), expense.due_date && day(expense.due_date)],
    [t("Entered by"), expense.entered_by],
    [t("Note"), expense.note],
  ];
  return (
    <>
      <DialogHeader>
        <DialogTitle>
          {t("Expense")} E-{expense.number}
        </DialogTitle>
        <DialogDescription>
          {money(expense.amount)} · {t("Paid so far")} {money(expense.paid)}
        </DialogDescription>
      </DialogHeader>
      <div>
        <StatusBadge expense={expense} />
      </div>
      <dl className="grid grid-cols-[repeat(auto-fill,minmax(10rem,1fr))] gap-3 text-sm">
        {rows
          .filter(([, value]) => value)
          .map(([name, value]) => (
            <div key={name}>
              <dt className="text-muted-foreground">{name}</dt>
              <dd className="[overflow-wrap:anywhere]">{value}</dd>
            </div>
          ))}
      </dl>
      {waiting && (!can.approve || expense.own) && (
        <Notice>{t("Someone else must approve this before it can be paid.")}</Notice>
      )}
      {waiting && can.approve && !expense.own && (
        <div className="flex flex-wrap gap-2">
          <Button
            disabled={step.isPending}
            onClick={() =>
              step.mutate({
                path: `${base}/decide/`,
                approve: true,
                version: expense.version,
              })
            }
          >
            {t("Approve {{amount}}", { amount: money(expense.amount) })}
          </Button>
          <ReasonDialog
            action={t("Refuse")}
            pending={step.isPending}
            onConfirm={(reason) =>
              step.mutate({
                path: `${base}/decide/`,
                approve: false,
                version: expense.version,
                reason,
              })
            }
          />
        </div>
      )}
      {expense.payments.length > 0 && (
        <section>
          <h2 className="text-base leading-6 font-semibold">{t("Payments")}</h2>
          <ul className="divide-y text-sm">
            {expense.payments.map((payment) => (
              <li
                key={payment.id}
                className="flex flex-wrap items-center justify-between gap-2 py-2"
              >
                <div className="min-w-0 grow">
                  {money(payment.amount)} ·{" "}
                  {METHODS[payment.method] ? t(METHODS[payment.method]) : payment.method} ·{" "}
                  {day(payment.date)}
                  {payment.reference && ` · ${payment.reference}`}
                  {payment.entered_date !== payment.date && (
                    <span className="block text-muted-foreground">
                      {t("Entered for {{day}}, after that day was closed", {
                        day: day(payment.entered_date),
                      })}
                    </span>
                  )}
                  {payment.cancelled && (
                    <span className="block text-muted-foreground">
                      <b>{t("Cancelled")}</b>: {payment.cancel_reason} (
                      {payment.cancelled_by})
                      {payment.reversed_on &&
                        ` · ${t("Back in the cash book on {{day}}", { day: day(payment.reversed_on) })}`}
                    </span>
                  )}
                </div>
                {!payment.cancelled && can.enter && (
                  <ReasonDialog
                    action={t("Cancel payment")}
                    size="sm"
                    pending={step.isPending}
                    onConfirm={(reason) =>
                      step.mutate({ path: `payments/${payment.id}/cancel/`, reason })
                    }
                  />
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
      {expense.status === "approved" && left > 0 && can.enter && (
        <PayForm
          key={left}
          left={left}
          pending={step.isPending}
          onPay={(body) => step.mutate({ path: `${base}/pay/`, ...body })}
        />
      )}
      <section>
        <h2 className="text-base leading-6 font-semibold">{t("History")}</h2>
        <ol className="flex flex-col gap-2 text-sm">
          {expense.events.map((event, index) => (
            <li key={index}>
              <b>{ACTIONS[event.action] ? t(ACTIONS[event.action]) : event.action}</b>{" "}
              <span className="text-muted-foreground">
                {event.by} · {formatDateTime(event.at)}
              </span>
              {event.reason && <span className="block">{event.reason}</span>}
              {event.changes.map((change) => (
                <span key={change.field} className="block text-muted-foreground">
                  {t(FIELDS[change.field] ?? change.field)}: {change.from || "–"} →{" "}
                  {change.to || "–"}
                </span>
              ))}
            </li>
          ))}
        </ol>
      </section>
      {can.enter && expense.status !== "cancelled" && (
        <DialogFooter>
          <ReasonDialog
            action={t("Cancel expense and its payments")}
            destructive
            pending={step.isPending}
            onConfirm={(reason) => step.mutate({ path: `${base}/cancel/`, reason })}
          />
          <Button variant="outline" onClick={onChange}>
            {t("Change")}
          </Button>
        </DialogFooter>
      )}
    </>
  );
}

function PayForm({
  left,
  pending,
  onPay,
}: {
  left: number;
  pending: boolean;
  onPay: (body: Record<string, string>) => void;
}) {
  const t = useT();
  const { today } = useBooks().config;
  const [draft, setDraft] = useState({
    amount: String(left),
    method: "",
    date: today,
    reference: "",
  });
  const set = (change: Partial<typeof draft>) => setDraft({ ...draft, ...change });
  const amount = Number(draft.amount);
  return (
    <section className="rounded-lg border p-3">
      <h2 className="text-base leading-6 font-semibold">
        {t("Pay this bill, {{amount}} left", { amount: money(left) })}
      </h2>
      <div className="mt-2 grid grid-cols-[repeat(auto-fill,minmax(10rem,1fr))] gap-3">
        <Labelled text={t("Amount")}>
          {(id) => (
            <RupeeInput
              id={id}
              max={left}
              value={draft.amount}
              onChange={(e) => set({ amount: e.target.value })}
            />
          )}
        </Labelled>
        <Labelled text={t("How was it paid?")}>
          {(id) => (
            <Choice
              id={id}
              value={draft.method}
              onChange={(method) => set({ method })}
              options={Object.fromEntries(
                Object.entries(METHODS).map(([key, name]) => [key, t(name)]),
              )}
            />
          )}
        </Labelled>
        <Labelled text={t("Paid on")}>
          {(id) => (
            <Input
              id={id}
              type="date"
              max={today}
              value={draft.date}
              onChange={(e) => set({ date: e.target.value })}
            />
          )}
        </Labelled>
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
      </div>
      <Button
        className="mt-3"
        disabled={
          pending || !draft.method || !draft.date || !(amount > 0 && amount <= left)
        }
        onClick={() => onPay(draft)}
      >
        {t("Save payment")}
      </Button>
    </section>
  );
}
