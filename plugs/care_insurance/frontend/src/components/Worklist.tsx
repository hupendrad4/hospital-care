import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useT } from "../context";

export const PAGE_SIZE = 20;

export interface Column<T> {
  label: string;
  cell: (row: T) => ReactNode;
  amount?: boolean;
}

/** A table when there is room, otherwise one card per row. */
export function Rows<T extends { id: string }>({
  rows,
  columns,
}: {
  rows: T[];
  columns: Column<T>[];
}) {
  return (
    <div className="@container">
      <div className="hidden @3xl:block">
        <Table>
          <TableHeader>
            <TableRow>
              {columns.map((column) => (
                <TableHead
                  key={column.label}
                  className={column.amount ? "text-right" : undefined}
                >
                  {column.label}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((row) => (
              <TableRow key={row.id}>
                {columns.map((column) => (
                  <TableCell
                    key={column.label}
                    className={
                      column.amount
                        ? "text-right tabular-nums"
                        : "whitespace-normal"
                    }
                  >
                    {column.cell(row)}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="flex flex-col gap-3 @3xl:hidden">
        {rows.map((row) => (
          <li key={row.id} className="rounded-lg border bg-card p-3">
            <dl className="flex flex-col gap-2 text-sm">
              {columns.map((column) => (
                <div
                  key={column.label}
                  className="flex items-start justify-between gap-4"
                >
                  <dt className="text-muted-foreground">{column.label}</dt>
                  <dd className="min-w-0 text-right wrap-anywhere tabular-nums">
                    {column.cell(row)}
                  </dd>
                </div>
              ))}
            </dl>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Pager({
  count,
  offset,
  onChange,
}: {
  count: number;
  offset: number;
  onChange: (offset: number) => void;
}) {
  const t = useT();
  if (count <= PAGE_SIZE) return null;
  return (
    <nav
      aria-label={t("Pages")}
      className="flex items-center justify-between gap-2 text-sm"
    >
      <span className="tabular-nums">
        {t("{{from}} to {{to}} of {{count}}", {
          from: offset + 1,
          to: Math.min(offset + PAGE_SIZE, count),
          count,
        })}
      </span>
      <div className="flex gap-2">
        <Button
          variant="outline"
          disabled={offset === 0}
          onClick={() => onChange(Math.max(0, offset - PAGE_SIZE))}
        >
          {t("Previous")}
        </Button>
        <Button
          variant="outline"
          disabled={offset + PAGE_SIZE >= count}
          onClick={() => onChange(offset + PAGE_SIZE)}
        >
          {t("Next")}
        </Button>
      </div>
    </nav>
  );
}
