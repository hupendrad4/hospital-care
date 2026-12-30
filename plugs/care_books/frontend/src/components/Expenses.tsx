import { useState } from "react";

import { ErrorState, Loading } from "@/components/Common";
import { ExpenseForm } from "@/components/ExpenseForm";
import { ExpenseView } from "@/components/ExpenseView";
import { MonthChoice } from "@/components/Month";
import { Empty, Notice, StatusBadge } from "@/components/Parts";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { booksPath } from "@/lib/api";
import { useApi, useBooks, useT } from "@/lib/books";
import { day, minus, money, monthDates } from "@/lib/money";
import type { Expense } from "@/types";

type List = "month" | "unpaid" | "waiting";

export function Expenses() {
  const t = useT();
  const { facilityId, config } = useBooks();
  const [list, setList] = useState<List>("month");
  const [month, setMonth] = useState(config.today.slice(0, 7));
  const [adding, setAdding] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const names: Record<List, string> = {
    month: t("By month"),
    unpaid: t("Unpaid bills"),
    waiting: t("Waiting for approval"),
  };
  const path =
    list === "month"
      ? `expenses/?${new URLSearchParams(monthDates(month, config.today))}`
      : `expenses/${list}/`;
  const found = useApi<{ expenses: Expense[]; more: boolean }>(
    booksPath(facilityId, path),
  );
  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div role="group" aria-label={t("Show")} className="flex flex-wrap gap-2">
          {(Object.keys(names) as List[]).map((name) => (
            <Button
              key={name}
              size="sm"
              variant={list === name ? "secondary" : "ghost"}
              aria-pressed={list === name}
              onClick={() => setList(name)}
            >
              {names[name]}
            </Button>
          ))}
        </div>
        {config.permissions.enter && (
          <Button
            disabled={!config.categories.length}
            onClick={() => setAdding(true)}
          >
            {t("Add an expense")}
          </Button>
        )}
      </div>
      {!config.categories.length && (
        <Notice>
          {t("Add expense categories in Accounts settings first, such as Rent.")}
        </Notice>
      )}
      {list === "month" && <MonthChoice month={month} onChange={setMonth} />}
      {found.error ? (
        <ErrorState error={found.error} retry={() => void found.refetch()} />
      ) : !found.data ? (
        <Loading />
      ) : !found.data.expenses.length ? (
        <Empty>{t("Nothing here")}</Empty>
      ) : (
        <>
          <ExpenseTable expenses={found.data.expenses} onOpen={setOpen} />
          {found.data.more && (
            <Notice>{t("Only the first 500 are shown.")}</Notice>
          )}
        </>
      )}
      {adding && <ExpenseForm onClose={() => setAdding(false)} />}
      {open && <ExpenseView id={open} onClose={() => setOpen(null)} />}
    </>
  );
}

function ExpenseTable({
  expenses,
  onOpen,
}: {
  expenses: Expense[];
  onOpen: (id: string) => void;
}) {
  const t = useT();
  const { today } = useBooks().config;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>{t("Number")}</TableHead>
          <TableHead>{t("Date")}</TableHead>
          <TableHead>{t("Category")}</TableHead>
          <TableHead>{t("Supplier")}</TableHead>
          <TableHead className="text-end">{t("Amount")}</TableHead>
          <TableHead className="text-end">{t("Left to pay")}</TableHead>
          <TableHead>{t("Pay by")}</TableHead>
          <TableHead>{t("Status")}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {expenses.map((row) => {
          const live = row.status === "approved" || row.status === "waiting";
          const left = live ? minus(row.amount, row.paid) : 0;
          return (
            <TableRow key={row.id}>
              <TableCell>
                <Button
                  size="sm"
                  variant="outline"
                  aria-label={t("Open expense {{number}}", { number: `E-${row.number}` })}
                  onClick={() => onOpen(row.id)}
                >
                  E-{row.number}
                </Button>
              </TableCell>
              <TableCell>{day(row.date)}</TableCell>
              <TableCell>{row.category.name}</TableCell>
              <TableCell>{row.supplier?.name ?? "–"}</TableCell>
              <TableCell className="text-end tabular-nums">{money(row.amount)}</TableCell>
              <TableCell className="text-end tabular-nums">
                {left > 0 ? money(left) : "–"}
              </TableCell>
              <TableCell>
                {left > 0 && row.due_date ? (
                  <>
                    {day(row.due_date)}
                    {row.due_date < today && (
                      <b className="block text-destructive">{t("Past its date")}</b>
                    )}
                  </>
                ) : (
                  "–"
                )}
              </TableCell>
              <TableCell>
                <StatusBadge expense={row} />
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}
