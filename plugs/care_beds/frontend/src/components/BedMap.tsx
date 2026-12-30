import { Search } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";

import { ErrorState, Labelled, Loading } from "@/components/Common";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { bedsPath } from "@/lib/api";
import { useApi, useBeds, useT } from "@/lib/beds";
import {
  byWard,
  categoryOf,
  COLORS,
  count,
  money,
  nights,
  period,
  STATE,
  STATES,
} from "@/lib/board";
import { formatDay, shiftDay, toDateInput } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Bed, Board, Category } from "@/types";

export interface Dates {
  from: string;
  to: string;
}
export const todayDates = (): Dates => {
  const from = toDateInput(new Date());
  return { from, to: shiftDay(from, 1) };
};

/** The seat-map view of every bed. Only a free bed can be pressed. */
export function BedMap({
  onPick,
  selected,
  patientId,
  dates,
  onDates,
  children,
}: {
  onPick?: (bed: Bed, board: Board) => void;
  selected?: string;
  /** Lets this patient use a bed that was booked for them. */
  patientId?: string;
  dates: Dates;
  /** Without this the board only shows today, as when admitting someone now. */
  onDates?: (dates: Dates) => void;
  children?: (board: Board) => ReactNode;
}) {
  const t = useT();
  const { facilityId } = useBeds();
  const [category, setCategory] = useState("");
  const [freeOnly, setFreeOnly] = useState(false);
  const [text, setText] = useState("");
  const query = useMemo(() => {
    const { start, end } = period(dates.from, dates.to);
    const params = new URLSearchParams({ end });
    // Without a start the server uses the current time on every refresh.
    if (dates.from !== toDateInput(new Date())) params.set("start", start);
    if (patientId) params.set("patient", patientId);
    return params.toString();
  }, [dates.from, dates.to, patientId]);
  // Others are booking at the same time, so keep the picture fresh.
  const board = useApi<Board>(bedsPath(facilityId, `board/?${query}`), {
    refetchInterval: 15_000,
  });

  const data = board.data;
  const wards = useMemo(() => {
    const search = text.trim().toLowerCase();
    return byWard(
      (data?.beds ?? []).filter(
        (bed) =>
          (!category || bed.category === category) &&
          (!freeOnly || bed.state === "free") &&
          (!search ||
            [bed.name, bed.ward?.name, bed.occupant?.patient?.name]
              .join(" ")
              .toLowerCase()
              .includes(search)),
      ),
    );
  }, [data, category, freeOnly, text]);

  return (
    <div className="flex flex-col gap-4">
      {onDates && <DatePicker dates={dates} onDates={onDates} />}
      {board.error && (
        <ErrorState error={board.error} retry={() => void board.refetch()} />
      )}
      {!data ? (
        !board.error && <Loading />
      ) : (
        <>
          <Totals beds={data.beds} />
          <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,19rem),1fr))] gap-3">
            {data.categories.map((item) => (
              <CategoryCard
                key={item.id}
                item={item}
                beds={data.beds.filter((b) => b.category === item.id)}
                active={category === item.id}
                onPress={() => setCategory(category === item.id ? "" : item.id)}
              />
            ))}
          </ul>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative min-w-48 grow @2xl:max-w-xs">
              <Search
                aria-hidden
                className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
              />
              <Input
                type="search"
                className="pl-9"
                aria-label={t("Search bed, ward or patient")}
                placeholder={t("Search bed, ward or patient")}
                value={text}
                onChange={(event) => setText(event.target.value)}
              />
            </div>
            <Button
              type="button"
              variant={freeOnly ? "default" : "outline"}
              aria-pressed={freeOnly}
              onClick={() => setFreeOnly(!freeOnly)}
            >
              {t("Free beds only")}
            </Button>
            {category && (
              <Button type="button" variant="ghost" onClick={() => setCategory("")}>
                {t("Show all categories")}
              </Button>
            )}
          </div>
          {wards.length === 0 && (
            <p className="rounded-md border p-6 text-center text-sm text-muted-foreground">
              {t("No beds match. Try another category or date.")}
            </p>
          )}
          {wards.map((ward) => (
            <section key={ward.id} aria-label={ward.name} className="rounded-lg border p-3">
              <h3 className="mb-3 flex flex-wrap items-baseline justify-between gap-2 font-semibold">
                {ward.name || t("No ward")}
                <span className="text-sm font-normal text-muted-foreground">
                  {t("{{free}} of {{total}} free", {
                    free: count(ward.beds).free,
                    total: ward.beds.length,
                  })}
                </span>
              </h3>
              <ul className="grid grid-cols-[repeat(auto-fill,minmax(8.5rem,1fr))] gap-2">
                {ward.beds.map((bed) => (
                  <li key={bed.id}>
                    <Tile
                      bed={bed}
                      end={data.end}
                      category={categoryOf(bed, data.categories)}
                      selected={bed.id === selected}
                      onPick={onPick && (() => onPick(bed, data))}
                    />
                  </li>
                ))}
              </ul>
            </section>
          ))}
          {children?.(data)}
        </>
      )}
    </div>
  );
}

function DatePicker({
  dates,
  onDates,
}: {
  dates: Dates;
  onDates: (dates: Dates) => void;
}) {
  const t = useT();
  const today = toDateInput(new Date());
  const count = nights(dates.from, dates.to);
  return (
    <div className="flex flex-wrap items-end gap-3 rounded-lg border bg-muted-background/50 p-3">
      <div className="w-44">
        <Labelled text={t("From")}>
          {(id) => (
            <Input
              id={id}
              type="date"
              min={today}
              value={dates.from}
              onChange={({ target: { value } }) =>
                value >= today &&
                onDates({
                  from: value,
                  to: dates.to > value ? dates.to : shiftDay(value, 1),
                })
              }
            />
          )}
        </Labelled>
      </div>
      <div className="w-44">
        <Labelled text={t("Until")}>
          {(id) => (
            <Input
              id={id}
              type="date"
              min={shiftDay(dates.from, 1)}
              value={dates.to}
              onChange={({ target: { value } }) =>
                value > dates.from && onDates({ ...dates, to: value })
              }
            />
          )}
        </Labelled>
      </div>
      <p className="pb-2 text-sm text-muted-foreground">
        {count === 1 ? t("1 night") : t("{{count}} nights", { count })}:{" "}
        {formatDay(`${dates.from}T00:00`)} {t("to")}{" "}
        {formatDay(`${dates.to}T00:00`)}
      </p>
    </div>
  );
}

function Totals({ beds }: { beds: Bed[] }) {
  const t = useT();
  const counts = count(beds);
  return (
    <div className="flex flex-col gap-2">
      <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
        <li className="font-semibold">
          {t("{{count}} beds", { count: beds.length })}
        </li>
        {STATES.map((state) => {
          const { icon: Icon, text, dot } = STATE[state];
          return (
            <li key={state} className="flex items-center gap-1.5">
              <span aria-hidden className={cn("size-2.5 rounded-full", dot)} />
              <Icon aria-hidden className="size-4 text-muted-foreground" />
              <span className="font-semibold">{counts[state]}</span> {t(text)}
            </li>
          );
        })}
      </ul>
      <div aria-hidden className="flex h-2 gap-0.5 overflow-hidden rounded-full">
        {STATES.filter((state) => counts[state]).map((state) => (
          <span
            key={state}
            className={STATE[state].dot}
            style={{ flexGrow: counts[state] }}
          />
        ))}
      </div>
    </div>
  );
}

function CategoryCard({
  item,
  beds,
  active,
  onPress,
}: {
  item: Category;
  beds: Bed[];
  active: boolean;
  onPress: () => void;
}) {
  const t = useT();
  const counts = count(beds);
  return (
    <li>
      <button
        type="button"
        aria-pressed={active}
        onClick={onPress}
        className={cn(
          "flex size-full cursor-pointer flex-col gap-1 rounded-lg border border-t-4 bg-card p-3 text-left hover:bg-muted-background focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
          COLORS[item.color] ?? COLORS.slate,
          active && "ring-2 ring-primary",
        )}
      >
        <span className="flex w-full flex-wrap items-baseline justify-between gap-x-2">
          <span className="font-semibold">{item.name}</span>
          <span>
            {item.price ? (
              <>
                <span className="hm-figure text-xl">{money(item.price)}</span>
                <span className="text-sm text-muted-foreground">
                  {" "}
                  {t("a day")}
                  {item.taxed && ` ${t("plus tax")}`}
                </span>
              </>
            ) : (
              <span className="text-sm text-muted-foreground">{t("No price set")}</span>
            )}
          </span>
        </span>
        <span className="text-sm text-muted-foreground">
          {item.amenities.join(" · ") || item.description}
        </span>
        <span className="mt-auto pt-1 text-sm">
          <span className="font-semibold">
            {t("{{free}} of {{total}} free", {
              free: counts.free,
              total: beds.length,
            })}
          </span>
          <span className="text-muted-foreground">
            {STATES.filter((s) => s !== "free" && counts[s])
              .map((s) => ` · ${counts[s]} ${t(STATE[s].text).toLowerCase()}`)
              .join("")}
          </span>
        </span>
      </button>
    </li>
  );
}

function Tile({
  bed,
  end,
  category,
  selected,
  onPick,
}: {
  bed: Bed;
  /** End of the dates on screen. */
  end: string;
  category?: Category;
  selected: boolean;
  onPick?: () => void;
}) {
  const t = useT();
  const { icon: Icon, text, tile } = STATE[bed.state];
  const next =
    bed.state === "free"
      ? bed.bookings.find((b) => new Date(b.start) >= new Date(end))
      : bed.bookings[0];
  const detail =
    bed.state === "occupied"
      ? bed.occupant?.patient?.name
      : bed.state === "reserved"
        ? (next?.patient_name ?? (next && `${t("until")} ${formatDay(next.end)}`))
        : bed.state === "out_of_use"
          ? bed.reason
          : bed.booked_for_patient
            ? t("Booked for this patient")
            : bed.state === "free" && next
              ? `${t("Booked from")} ${formatDay(next.start)}`
              : undefined;
  const free = bed.state === "free";
  return (
    <button
      type="button"
      disabled={!free || !onPick}
      aria-pressed={free && onPick ? selected : undefined}
      title={[bed.name, t(text), detail].filter(Boolean).join(", ")}
      onClick={onPick}
      className={cn(
        "flex h-24 w-full flex-col justify-between rounded-lg border-2 border-b-4 p-2 text-left text-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
        tile,
        free ? "enabled:cursor-pointer enabled:hover:bg-green-200 dark:enabled:hover:bg-green-900" : "cursor-not-allowed",
        selected && "ring-2 ring-primary ring-offset-2",
      )}
    >
      <span className="flex w-full items-center justify-between gap-1 font-semibold">
        <span className="truncate">{bed.name}</span>
        <Icon aria-hidden className="size-4 shrink-0" />
      </span>
      <span className="w-full min-w-0">
        <span className="block font-medium">{t(text)}</span>
        <span className="block truncate text-xs">
          {detail ?? (free && category?.price ? money(category.price) : "\u00a0")}
        </span>
      </span>
    </button>
  );
}
