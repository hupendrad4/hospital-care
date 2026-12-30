import { Download } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatDate } from "@/lib/format";
import { useT } from "@/lib/reports";
import { download, toCsv } from "@/lib/report";

/** The same numbers as the charts, to read, print or open in Excel. */
export function Days<T extends { date: string }>({
  file,
  days,
  columns,
  format = String,
}: {
  file: string;
  days: T[];
  columns: { title: string; read: (day: T) => number | null }[];
  format?: (value: number) => string;
}) {
  const t = useT();
  return (
    <section aria-label={t("Day by day")} className="rounded-lg border bg-card p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base leading-6 font-semibold">{t("Day by day")}</h2>
        <Button
          variant="outline"
          size="sm"
          onClick={() =>
            download(
              `${file}.csv`,
              toCsv([
                [t("Date"), ...columns.map((c) => c.title)],
                ...days.map((day) => [day.date, ...columns.map((c) => c.read(day))]),
              ]),
            )
          }
        >
          <Download aria-hidden />
          {t("Download for Excel")}
        </Button>
      </div>
      <div className="max-h-96 overflow-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("Date")}</TableHead>
              {columns.map((c) => (
                <TableHead key={c.title} className="text-end">
                  {c.title}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {[...days].reverse().map((day) => (
              <TableRow key={day.date}>
                <TableCell>{formatDate(`${day.date}T00:00`)}</TableCell>
                {columns.map((c) => {
                  const value = c.read(day);
                  return (
                    <TableCell key={c.title} className="text-end tabular-nums">
                      {value === null ? "–" : format(value)}
                    </TableCell>
                  );
                })}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </section>
  );
}
