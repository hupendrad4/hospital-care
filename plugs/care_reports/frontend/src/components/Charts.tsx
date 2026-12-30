import type { ReactNode } from "react";

import { useT } from "@/lib/reports";
import { short, ticks, type Point } from "@/lib/report";
import { cn } from "@/lib/utils";

/** Fixed order, checked for colour-blind readers in light and dark. */
const FILL = [
  "bg-[#007a6d] dark:bg-[#1f9d90]",
  "bg-[#d9704a] dark:bg-[#d9754f]",
];

export function Panel({
  title,
  hint,
  children,
  className,
}: {
  title: string;
  hint?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      aria-label={title}
      className={cn("min-w-0 rounded-lg border bg-card p-4", className)}
    >
      <h2 className="text-base leading-6 font-semibold">{title}</h2>
      {hint && <p className="text-sm text-muted-foreground">{hint}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}

export function Tiles({ children }: { children: ReactNode }) {
  return (
    <dl className="grid grid-cols-[repeat(auto-fill,minmax(10.5rem,1fr))] gap-3">
      {children}
    </dl>
  );
}

export function Tile({
  label,
  value,
  note,
}: {
  label: string;
  value: ReactNode;
  note?: ReactNode;
}) {
  return (
    <div className="flex flex-col rounded-lg border bg-card p-4">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="hm-figure mt-1 text-2xl">{value}</dd>
      {note && <dd className="text-sm text-muted-foreground">{note}</dd>}
    </div>
  );
}

/** Upright bars over time. Each group can be hovered, tapped or reached by Tab. */
export function Columns({
  points,
  names,
  format,
}: {
  points: Point[];
  names: string[];
  format: (value: number) => string;
}) {
  const t = useT();
  const marks = ticks(Math.max(...points.flatMap((p) => p.values), 0));
  const top = marks.at(-1)!;
  // At most about eight dates, or they run into each other.
  const every = Math.ceil(points.length / 8);
  if (points.every((p) => p.values.every((v) => v <= 0)))
    return (
      <p className="py-8 text-center text-sm text-muted-foreground">
        {t("Nothing recorded on these dates")}
      </p>
    );
  return (
    <div>
      {names.length > 1 && (
        <ul className="mb-3 flex flex-wrap gap-4 text-sm">
          {names.map((name, index) => (
            <li key={name} className="flex items-center gap-2">
              <span aria-hidden className={cn("size-3 rounded-sm", FILL[index])} />
              {name}
            </li>
          ))}
        </ul>
      )}
      <div className="flex gap-2">
        <div aria-hidden className="relative h-52 w-10 shrink-0 text-xs text-muted-foreground tabular-nums">
          {marks.map((mark) => (
            <span
              key={mark}
              className="absolute right-0 translate-y-1/2"
              style={{ bottom: `${(mark / top) * 100}%` }}
            >
              {short(mark)}
            </span>
          ))}
        </div>
        <div className="min-w-0 grow">
          <div className="relative h-52">
            {marks.map((mark) => (
              <span
                key={mark}
                aria-hidden
                className="absolute inset-x-0 border-t border-soft-border"
                style={{ bottom: `${(mark / top) * 100}%` }}
              />
            ))}
            <ul className="absolute inset-0 flex">
              {points.map((point, index) => (
                <li
                  key={point.title}
                  tabIndex={0}
                  aria-label={`${point.title}: ${names
                    .map((name, i) => `${name} ${format(point.values[i])}`)
                    .join(", ")}`}
                  // A share of the whole chart, as CSS measures padding from the parent.
                  style={{ paddingInline: `${16 / points.length}%` }}
                  className="group relative flex h-full min-w-0 flex-1 items-end justify-center gap-0.5 outline-none hover:bg-muted/60 focus-visible:bg-muted/60"
                >
                  {point.values.map((value, i) => (
                    <span
                      key={names[i]}
                      aria-hidden
                      className={cn("w-full max-w-6 rounded-t", FILL[i])}
                      style={{ height: `${Math.max(value / top, 0) * 100}%` }}
                    />
                  ))}
                  <span
                    aria-hidden
                    className={cn(
                      "pointer-events-none absolute bottom-full z-10 mb-1 [display:none] rounded-md border bg-popover px-3 py-2 text-sm whitespace-nowrap text-popover-foreground shadow-md group-hover:[display:block] group-focus-visible:[display:block]",
                      index > points.length / 2 ? "right-0" : "left-0",
                    )}
                  >
                    <b className="block">{point.title}</b>
                    {names.map((name, i) => (
                      <span key={name} className="block">
                        {name}: {format(point.values[i])}
                      </span>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          </div>
          <div aria-hidden className="mt-2 flex text-xs text-muted-foreground">
            {points.map((point, index) => (
              <span key={point.title} className="flex min-w-0 flex-1 justify-center">
                <span className="whitespace-nowrap">
                  {index % every === 0 ? point.label : ""}
                </span>
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

/** Amounts side by side, largest first. */
export function Bars({
  rows,
  format,
}: {
  rows: { name: string; amount: number }[];
  format: (value: number) => string;
}) {
  const t = useT();
  const largest = Math.max(...rows.map((row) => row.amount), 0);
  if (!rows.length)
    return (
      <p className="py-4 text-sm text-muted-foreground">
        {t("Nothing recorded on these dates")}
      </p>
    );
  return (
    <ul className="flex flex-col gap-3 text-sm">
      {rows.map((row) => (
        <li key={row.name}>
          <span className="flex justify-between gap-3">
            <span className="min-w-0 [overflow-wrap:anywhere]">{row.name}</span>
            <span className="shrink-0 font-medium tabular-nums">
              {format(row.amount)}
            </span>
          </span>
          <span aria-hidden className="mt-1 block h-2">
            <span
              className={cn("block h-full rounded-r", FILL[0])}
              style={{
                width: `${largest ? Math.max(row.amount / largest, 0) * 100 : 0}%`,
              }}
            />
          </span>
        </li>
      ))}
    </ul>
  );
}

/** How much of something is used. */
export function Meter({
  name,
  value,
  total,
  note,
}: {
  name: string;
  value: number;
  total: number;
  note?: string;
}) {
  const share = total ? Math.round((value / total) * 100) : 0;
  return (
    <li className="text-sm">
      <span className="flex justify-between gap-3">
        <span className="font-medium">{name}</span>
        <span className="tabular-nums">
          {value} / {total} ({share}%)
        </span>
      </span>
      <span
        aria-hidden
        className="mt-1 block h-2 overflow-hidden rounded-full bg-[#d3e8e4] dark:bg-[#1d4f4a]"
      >
        <span
          className={cn("block h-full rounded-full", FILL[0])}
          style={{ width: `${share}%` }}
        />
      </span>
      {note && <span className="text-muted-foreground">{note}</span>}
    </li>
  );
}
