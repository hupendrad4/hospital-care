import {
  Ban,
  CircleHelp,
  Printer,
  Tags,
  TriangleAlert,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Choice, ErrorState, Labelled, Loading, Section } from "@/components/Common";
import { PlateText } from "@/components/PlateText";
import { PrintSheet, type PrintKind } from "@/components/PrintSheet";
import { ReasonDialog } from "@/components/ReasonDialog";
import { Badge } from "@/components/ui/badge";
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
import { kitchenPath } from "@/lib/api";
import { formatDateTime, formatTime, shiftDay } from "@/lib/format";
import { useApi, useKitchen, useT, useWrite } from "@/lib/kitchen";
import {
  byWard,
  canDeliver,
  canPrepare,
  CHOICES,
  clock,
  EXTRA_STATUSES,
  hasTray,
  isWrong,
  needsLabel,
  placeOf,
  STATUSES,
  totalsOf,
} from "@/lib/meals";
import { cn } from "@/lib/utils";
import type { MealList, NoMeals, Row, Status } from "@/types";

type Mark = (status: Status, rows: Row[], reason?: string) => void;

const TONE = {
  to_prepare: "secondary",
  prepared: "blue",
  delivered: "green",
  not_eaten: "orange",
} as const;

export function MealListView() {
  const t = useT();
  const { facilityId, config } = useKitchen();
  // Empty means today and the meal now being made. The server decides both, so a
  // screen left open moves on by itself, also past midnight.
  const [chosen, setChosen] = useState("");
  const [meal, setMeal] = useState("");
  const list = useApi<MealList | NoMeals>(
    kitchenPath(
      facilityId,
      `list/?${new URLSearchParams({ ...(chosen && { day: chosen }), ...(meal && { meal }) })}`,
    ),
    // The kitchen leaves this open, and diets change.
    { refetchInterval: 30_000 },
  );
  const data = list.data;
  const today = data?.today ?? config.today;
  const day = chosen || today;
  const lastDay = shiftDay(today, 7);
  const go = (next: string) => {
    setChosen(next === today ? "" : next);
    setMeal("");
  };
  return (
    <>
      <div className="flex flex-wrap items-end gap-2">
        <Button variant="outline" onClick={() => go(shiftDay(day, -1))}>
          {t("Day before")}
        </Button>
        <div className="max-w-44">
          <Labelled text={t("Day")}>
            {(id) => (
              <Input
                id={id}
                type="date"
                max={lastDay}
                value={day}
                onChange={(event) => go(event.target.value)}
              />
            )}
          </Labelled>
        </div>
        <Button
          variant="outline"
          disabled={day >= lastDay}
          onClick={() => go(shiftDay(day, 1))}
        >
          {t("Day after")}
        </Button>
        {day !== today && (
          <Button variant="outline" onClick={() => go(today)}>
            {t("Today")}
          </Button>
        )}
      </div>
      {data && data.meals.length > 0 && (
        <div role="group" aria-label={t("Meal")} className="flex flex-wrap gap-2">
          {data.meals.map((item) => (
            <Button
              key={item.id}
              variant={data.meal?.id === item.id ? "default" : "outline"}
              aria-pressed={data.meal?.id === item.id}
              onClick={() => setMeal(item.id)}
            >
              {item.name}, {clock(item.serve_time)}
            </Button>
          ))}
        </div>
      )}
      {/* An old list must not look current when it can no longer be refreshed. */}
      {list.error ? (
        <ErrorState error={list.error} retry={() => void list.refetch()} />
      ) : !data ? (
        <Loading />
      ) : data.meal ? (
        <OneMeal key={`${data.day} ${data.meal.id}`} data={data} />
      ) : (
        <p className="rounded-lg border p-8 text-center text-sm">
          {config.permissions.manage
            ? t("No meal times yet. Add them in Diets and meal times.")
            : t("No meal times yet. Ask the hospital administrator to add them.")}
        </p>
      )}
    </>
  );
}

function OneMeal({ data }: { data: MealList }) {
  const t = useT();
  const can = useKitchen().config.permissions;
  const [ward, setWard] = useState("");
  const [printing, setPrinting] = useState<PrintKind | null>(null);
  const send = useWrite(
    (body: object) => ({ path: "trays/", body }),
    (result: { done: number; skipped: { name: string }[] }) => {
      toast.success(t("Meals marked: {{number}}", { number: result.done }));
      if (result.skipped.length)
        toast.warning(
          t("Left out because something changed. Look at them again: {{list}}", {
            list: result.skipped.map((item) => item.name).join(", "),
          }),
        );
    },
  );
  const mark: Mark = (status, rows, reason = "") =>
    send.mutate({
      day: data.day,
      meal: data.meal.id,
      status,
      reason,
      trays: rows.map(({ encounter, seen }) => ({ encounter, seen })),
    });
  const mayMark = can.update && data.can_mark;
  const wards = [...new Set([...data.rows, ...data.extras].map((row) => row.ward))];
  const inWard = <T extends { ward: string }>(rows: T[]) =>
    ward ? rows.filter((row) => row.ward === ward) : rows;
  const rows = inWard(data.rows);
  const held = rows.filter((row) => row.state === "nothing_by_mouth");
  const missing = rows.filter((row) => row.state === "no_diet");
  const wrong = rows.filter(isWrong);
  const totals = totalsOf(rows);
  const shown = { ...data, rows, extras: inWard(data.extras) };
  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-48 max-w-72 grow">
          <Labelled text={t("Ward")}>
            {(id) => (
              <Choice
                id={id}
                value={ward}
                onChange={setWard}
                none={t("All wards")}
                options={Object.fromEntries(
                  wards.filter(Boolean).map((name) => [name, name]),
                )}
              />
            )}
          </Labelled>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setPrinting("list")}>
            <Printer />
            {t("Print list")}
          </Button>
          <Button
            variant="outline"
            disabled={!rows.some(needsLabel)}
            onClick={() => setPrinting("labels")}
          >
            <Tags />
            {t("Print tray labels")}
          </Button>
        </div>
      </div>
      <p className="text-sm text-muted-foreground">
        {data.can_mark
          ? t("Cut-off for changes: {{cutoff}}. List as of {{time}}.", {
              cutoff: formatDateTime(data.meal.cutoff),
              time: formatTime(data.now),
            })
          : data.day < data.today
            ? t("An earlier day. Only meals that were marked are shown.")
            : t("A plan for this day, from who is here now. Meals can be marked on the day itself.")}
      </p>
      {wrong.length > 0 && (
        <Warning
          icon={<TriangleAlert />}
          title={t("Prepared trays that are no longer right: {{number}}", {
            number: wrong.length,
          })}
        >
          <p>{t("Do not deliver these until you have checked them. They are marked in the list below.")}</p>
        </Warning>
      )}
      {held.length > 0 && (
        <Warning icon={<Ban />} title={t("Nothing by mouth. Do not give food or drink")}>
          <ul className="flex flex-col gap-1">
            {held.map((row) => (
              <li key={row.encounter}>
                <b>{row.name}</b>, {placeOf(row) || t("No bed yet")} ·{" "}
                {row.hold?.end
                  ? t("until {{time}}", { time: formatDateTime(row.hold.end) })
                  : t("until the doctor or nurse ends it")}
              </li>
            ))}
          </ul>
        </Warning>
      )}
      {missing.length > 0 && (
        <div className="rounded-lg border border-amber-500 bg-amber-50 p-4 text-sm text-amber-950">
          <h2 className="flex items-center gap-2 text-base leading-6 font-semibold">
            <CircleHelp className="size-5" aria-hidden />
            {t("No diet order yet. Ask the nurse")}
          </h2>
          <ul className="mt-2 flex flex-col gap-1">
            {missing.map((row) => (
              <li key={row.encounter}>
                <b>{row.name}</b>, {placeOf(row) || t("No bed yet")}
                {row.allergies.length > 0 &&
                  ` · ${t("Food allergy: {{list}}", { list: row.allergies.join(", ") })}`}
              </li>
            ))}
          </ul>
        </div>
      )}
      {totals.length > 0 && (
        <Section title={t("How many of each")}>
          <ul className="grid grid-cols-[repeat(auto-fill,minmax(11rem,1fr))] gap-2">
            {totals.map((total) => (
              <li
                key={`${total.diet} ${total.choice}`}
                className="rounded-lg border bg-card p-3 text-sm"
              >
                <b className="hm-figure block text-2xl leading-8">{total.count}</b>
                {total.diet}, {t(CHOICES[total.choice])}
              </li>
            ))}
          </ul>
        </Section>
      )}
      {!rows.some(hasTray) && (
        <p className="rounded-lg border p-8 text-center text-sm">
          {t("No meals to show here.")}
        </p>
      )}
      {byWard(rows).map(([name, trays]) => (
        <Ward
          key={name}
          name={name}
          rows={trays}
          mark={mayMark ? mark : undefined}
          pending={send.isPending}
        />
      ))}
      <Extras data={shown} mayMark={mayMark} />
      {printing && (
        <PrintSheet kind={printing} data={shown} ward={ward} onDone={() => setPrinting(null)} />
      )}
    </>
  );
}

function Warning({
  icon,
  title,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div
      role="alert"
      className="rounded-lg border-2 border-red-600 bg-red-50 p-4 text-sm text-red-950"
    >
      <h2 className="mb-2 flex items-center gap-2 text-base leading-6 font-semibold">
        <span aria-hidden className="[&>svg]:size-5">
          {icon}
        </span>
        {title}
      </h2>
      {children}
    </div>
  );
}

function Ward({
  name,
  rows,
  mark,
  pending,
}: {
  name: string;
  rows: Row[];
  mark?: Mark;
  pending: boolean;
}) {
  const t = useT();
  const [asking, setAsking] = useState<"prepared" | "delivered" | null>(null);
  const toPrepare = rows.filter(canPrepare);
  const toDeliver = rows.filter(canDeliver);
  const chosen = asking === "delivered" ? toDeliver : toPrepare;
  return (
    <Section
      title={name || t("No bed yet")}
      actions={
        mark && (
          <div className="flex flex-wrap gap-2">
            {toPrepare.length > 0 && (
              <Button size="sm" variant="outline" onClick={() => setAsking("prepared")}>
                {t("Mark ward as prepared ({{number}})", { number: toPrepare.length })}
              </Button>
            )}
            {toDeliver.length > 0 && (
              <Button size="sm" onClick={() => setAsking("delivered")}>
                {t("Mark ward as delivered ({{number}})", { number: toDeliver.length })}
              </Button>
            )}
          </div>
        )
      }
    >
      <ul className="divide-y rounded-lg border bg-card">
        {rows.map((row) => (
          <TrayRow key={row.encounter} row={row} mark={mark} pending={pending} />
        ))}
      </ul>
      {mark && (
        <Dialog open={asking !== null} onOpenChange={(open) => !open && setAsking(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>
                {asking === "delivered"
                  ? t("Mark ward as delivered")
                  : t("Mark ward as prepared")}
              </DialogTitle>
              <DialogDescription>
                {t("{{ward}}: {{number}} meals. Trays that changed are left out.", {
                  ward: name || t("No bed yet"),
                  number: chosen.length,
                })}
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button variant="outline" onClick={() => setAsking(null)}>
                {t("Go back")}
              </Button>
              <Button
                disabled={pending || !chosen.length}
                onClick={() => {
                  if (asking) mark(asking, chosen);
                  setAsking(null);
                }}
              >
                {t("Confirm")}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </Section>
  );
}

function TrayRow({
  row,
  mark,
  pending,
}: {
  row: Row;
  mark?: Mark;
  pending: boolean;
}) {
  const t = useT();
  const last = row.steps.at(-1);
  const wrong = isWrong(row);
  const button = (
    status: Status,
    text: string,
    variant: "default" | "outline" = "default",
  ) => (
    <Button
      size="sm"
      variant={variant}
      disabled={pending}
      aria-label={`${text}: ${row.name}`}
      onClick={() => mark?.(status, [row])}
    >
      {text}
    </Button>
  );
  return (
    <li
      className={cn(
        "flex flex-wrap items-start gap-x-4 gap-y-2 p-3",
        wrong && "border-l-4 border-l-red-600 bg-red-50 text-red-950",
      )}
    >
      <div className="w-44 text-sm [overflow-wrap:anywhere]">
        <b className="block text-base leading-6">{row.name}</b>
        {row.bed || t("No bed yet")}
      </div>
      <div className="min-w-48 flex-1">
        {wrong && <Changes row={row} />}
        {row.state !== "nothing_by_mouth" && row.state !== "left" && (
          <PlateText plate={row} />
        )}
        {row.wait_until && (
          <p className="mt-1 flex items-start gap-1 text-sm font-semibold text-red-800">
            <Ban className="mt-0.5 size-4 shrink-0" aria-hidden />
            {t("Nothing by mouth until {{time}}. Do not deliver before then", {
              time: formatTime(row.wait_until),
            })}
          </p>
        )}
        {row.late && !wrong && (
          <Badge variant="amber" className="mt-1">
            {t("Ordered after the cut-off")}
          </Badge>
        )}
      </div>
      <div className="flex min-w-48 flex-col items-start gap-2">
        <Badge variant={TONE[row.status]}>{t(STATUSES[row.status])}</Badge>
        {last && row.status !== "to_prepare" && (
          <p className="max-w-60 text-xs text-muted-foreground [overflow-wrap:anywhere]">
            {last.by ?? t("Unknown")}, {formatTime(last.at)}
            {last.reason && `. ${last.reason}`}
          </p>
        )}
        {mark && (
          <div className="flex flex-wrap gap-2">
            {canPrepare(row) && button("prepared", t("Prepared"))}
            {canDeliver(row) && button("delivered", t("Delivered"))}
            {wrong && row.state === "serve" && button("prepared", t("Tray corrected"))}
            {(row.status === "prepared" || row.status === "delivered") && (
              <ReasonDialog
                size="sm"
                action={wrong && row.state !== "serve" ? t("Take tray back") : t("Not eaten")}
                description={t("{{name}}: for example refused, asleep, away for a test.", {
                  name: row.name,
                })}
                pending={pending}
                onConfirm={(reason) => mark("not_eaten", [row], reason)}
              />
            )}
            {row.status === "prepared" && button("to_prepare", t("Undo"), "outline")}
            {row.status === "delivered" && button("prepared", t("Undo"), "outline")}
            {row.status === "not_eaten" &&
              row.state === "serve" &&
              button("to_prepare", t("Make a new tray"), "outline")}
          </div>
        )}
      </div>
    </li>
  );
}

/** Why a finished tray may not go out, in words and not only in red. */
function Changes({ row }: { row: Row }) {
  const t = useT();
  return (
    <div className="mb-2 flex flex-col gap-1 text-sm font-semibold">
      {row.changes.includes("left") && (
        <p>{t("The patient has left the hospital. Do not deliver")}</p>
      )}
      {row.changes.includes("nothing_by_mouth") && (
        <p>{t("Nothing by mouth now. Do not deliver")}</p>
      )}
      {row.changes.includes("bed") && row.was && (
        <p>
          {t("The patient moved. The tray is for {{old}}, now in {{new}}", {
            old: placeOf(row.was) || t("No bed yet"),
            new: placeOf(row) || t("No bed yet"),
          })}
        </p>
      )}
      {row.changes.includes("diet") &&
        row.was &&
        !row.changes.includes("nothing_by_mouth") && (
          <>
            <p>{t("The diet changed after this tray was prepared. On the tray now:")}</p>
            <div className="border-l-2 border-red-300 pl-2 font-normal">
              <PlateText plate={row.was} />
            </div>
            <p>{t("It should be:")}</p>
          </>
        )}
    </div>
  );
}

function Extras({ data, mayMark }: { data: MealList; mayMark: boolean }) {
  const t = useT();
  const deliver = useWrite(
    (id: string) => ({ path: `extras/${id}/deliver/` }),
    () => toast.success(t("Visitor meal delivered")),
  );
  if (!data.extras.length) return null;
  return (
    <Section title={t("Meals for visitors")}>
      <ul className="divide-y rounded-lg border bg-card text-sm">
        {data.extras.map((extra) => (
          <li key={extra.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 p-3">
            <div className="min-w-48 flex-1 [overflow-wrap:anywhere]">
              <b>
                {extra.quantity} × {t(CHOICES[extra.choice])}
              </b>
              <p>
                {placeOf(extra) || t("No bed yet")} (
                {t("visitor of {{name}}", { name: extra.name })})
              </p>
              {extra.note && <p>{extra.note}</p>}
            </div>
            {extra.left && extra.status === "ordered" ? (
              <Badge variant="red">{t("Patient has left. Do not deliver")}</Badge>
            ) : (
              <Badge variant={extra.status === "delivered" ? "green" : "secondary"}>
                {t(EXTRA_STATUSES[extra.status])}
              </Badge>
            )}
            {mayMark && extra.status === "ordered" && !extra.left && (
              <Button
                size="sm"
                disabled={deliver.isPending}
                aria-label={`${t("Delivered")}: ${placeOf(extra)}`}
                onClick={() => deliver.mutate(extra.id)}
              >
                {t("Delivered")}
              </Button>
            )}
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted-foreground">
        {t("If the hospital set a price, it is added to the patient's bill on delivery.")}
      </p>
    </Section>
  );
}
