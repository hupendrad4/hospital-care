import { useCallback, type ComponentProps, type ReactNode } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { useT } from "@/lib/books";
import { day, minus } from "@/lib/money";
import type { Expense, Moved } from "@/types";

export function Empty({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-lg border p-6 text-center text-sm text-muted-foreground">
      {children}
    </p>
  );
}

export function Notice({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
      {children}
    </div>
  );
}

export function RupeeInput(props: ComponentProps<typeof Input>) {
  return <Input type="number" inputMode="decimal" min={0} step="0.01" {...props} />;
}

/** Always in words: colour alone would not say it. */
export function StatusBadge({ expense }: { expense: Expense }) {
  const t = useT();
  if (expense.status === "waiting")
    return <Badge variant="yellow">{t("Waiting for approval")}</Badge>;
  if (expense.status === "refused")
    return <Badge variant="destructive">{t("Refused")}</Badge>;
  if (expense.status === "cancelled")
    return <Badge variant="secondary">{t("Cancelled")}</Badge>;
  if (minus(expense.amount, expense.paid) <= 0)
    return <Badge variant="green">{t("Paid")}</Badge>;
  return (
    <Badge variant="outline">{expense.paid ? t("Part paid") : t("Not paid")}</Badge>
  );
}

/** Says it saved, and where a cash entry went if its own day was closed. */
export function useSaved() {
  const t = useT();
  return useCallback(
    (result: unknown) => {
      const moved = (result as Moved | null)?.moved_to;
      if (moved)
        toast.warning(
          t("Saved. That day's cash is closed, so this is in the cash book of {{day}}", {
            day: day(moved),
          }),
          { duration: 10_000 },
        );
      else toast.success(t("Saved"));
    },
    [t],
  );
}
