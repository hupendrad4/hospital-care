import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Choice, ErrorState, Loading } from "@/components/Common";
import { DutyDialog, type Cell } from "@/components/DutyDialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { shiftsPath } from "@/lib/api";
import { formatDay, formatTime, shiftDay } from "@/lib/format";
import { colorOf, gaps, hours, span, weekDays } from "@/lib/roster";
import { useApi, usePlaced, useShifts, useT, useWrite } from "@/lib/shifts";
import { cn } from "@/lib/utils";
import type { Placed, Week } from "@/types";

const NOWHERE = "none";

export function WeekView() {
  const t = useT();
  const { facilityId, config } = useShifts();
  const manage = config.permissions.manage;
  const [start, setStart] = useState(config.today);
  const [ward, setWard] = useState("");
  const [text, setText] = useState("");
  const [onlyPlanned, setOnlyPlanned] = useState(!manage);
  const [cell, setCell] = useState<Cell | null>(null);
  const week = useApi<Week>(shiftsPath(facilityId, `week/?start=${start}`), {
    refetchInterval: 30_000,
  });
  const placed = usePlaced();
  const copy = useWrite(
    (day: string) => ({ path: "week/copy/", body: { start: day } }),
    (result: Placed) => placed(result),
  );
  const publish = useWrite(
    (day: string) => ({ path: "week/publish/", body: { start: day } }),
    () => toast.success(t("Published. Staff can see it now.")),
  );
  if (week.error)
    return <ErrorState error={week.error} retry={() => void week.refetch()} />;
  if (!week.data) return <Loading />;
  const data = week.data;
  const days = weekDays(data.start);
  const inWard = (id: string | undefined) => !ward || (id ?? NOWHERE) === ward;
  const duties = data.duties.filter((duty) => inWard(duty.location?.id));
  const drafts = data.duties.filter((duty) => !duty.published).length;
  const search = text.trim().toLowerCase();
  const staff = data.staff.filter(
    (person) =>
      (!search ||
        [person.name, ...person.jobs, ...person.departments]
          .join(" ")
          .toLowerCase()
          .includes(search)) &&
      (!(onlyPlanned || ward) || duties.some((d) => d.user.id === person.id)),
  );
  const names = Object.fromEntries(
    [...data.places, ...data.types].map((item) => [item.id, item.name]),
  );
  const needs = (data.needs ?? []).filter((need) => inWard(need.location));
  const short = days.map((day) => gaps(day, needs, data.duties));
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="outline"
          size="icon"
          aria-label={t("Week before")}
          onClick={() => setStart(shiftDay(data.start, -7))}
        >
          <ChevronLeft />
        </Button>
        <Button
          variant="outline"
          size="icon"
          aria-label={t("Week after")}
          onClick={() => setStart(shiftDay(data.start, 7))}
        >
          <ChevronRight />
        </Button>
        <b className="min-w-56 text-base font-semibold">
          {formatDay(days[0])} – {formatDay(days[6])}
        </b>
        {!days.includes(config.today) && (
          <Button variant="ghost" onClick={() => setStart(config.today)}>
            {t("This week")}
          </Button>
        )}
        {manage && (
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              disabled={copy.isPending}
              onClick={() => copy.mutate(data.start)}
            >
              {t("Copy the week before")}
            </Button>
            <Button
              disabled={!drafts || publish.isPending}
              onClick={() => publish.mutate(data.start)}
            >
              {drafts
                ? t("Publish {{number}} new", { number: drafts })
                : t("All published")}
            </Button>
          </div>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <div className="max-w-72 min-w-48 grow">
          <Choice
            label={t("Ward")}
            value={ward}
            onChange={setWard}
            none={t("All wards")}
            options={{
              ...Object.fromEntries(data.places.map((p) => [p.id, p.name])),
              [NOWHERE]: t("No ward"),
            }}
          />
        </div>
        <Input
          type="search"
          className="max-w-72 min-w-48 grow"
          aria-label={t("Search name or job")}
          placeholder={t("Search name or job")}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <Button
          variant={onlyPlanned ? "default" : "outline"}
          aria-pressed={onlyPlanned}
          onClick={() => setOnlyPlanned(!onlyPlanned)}
        >
          {t("Only people with shifts")}
        </Button>
      </div>
      <ul className="flex flex-wrap gap-2 text-xs" aria-label={t("Shifts")}>
        {data.types.map((type) => (
          <li key={type.id} className={cn("rounded border px-2 py-1", colorOf(type.color))}>
            <b>{type.name}</b> {span(type)}
          </li>
        ))}
        {manage && (
          <li className="rounded border border-dashed border-strong-border px-2 py-1">
            {t("Dashed: not published yet")}
          </li>
        )}
      </ul>
      {manage && !data.types.length && (
        <p className="rounded-lg border p-6 text-center text-sm">
          {t("First add your shifts, such as Morning and Night, in Shift settings.")}
        </p>
      )}
      <div className="overflow-x-auto rounded-lg border bg-card">
        <table className="w-full min-w-4xl table-fixed border-collapse text-sm">
          <thead>
            <tr className="border-b">
              <th scope="col" className="sticky left-0 z-10 w-48 bg-card p-2 text-left font-medium">
                {t("Name")}
              </th>
              {days.map((day) => (
                <th
                  key={day}
                  scope="col"
                  aria-current={day === config.today ? "date" : undefined}
                  className={cn(
                    "border-l p-2 text-left font-medium",
                    day === config.today && "bg-primary-100 dark:bg-primary-900",
                  )}
                >
                  {formatDay(day)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {needs.length > 0 && (
              <tr className="border-b align-top">
                <th scope="row" className="sticky left-0 z-10 bg-card p-2 text-left font-medium">
                  {t("Too few people")}
                </th>
                {short.map((list, index) => (
                  <td key={days[index]} className="border-l p-2 text-xs">
                    {list.length ? (
                      <ul className="flex flex-col gap-1">
                        {list.map((need) => (
                          <li
                            key={need.location + need.shift}
                            className="rounded border border-red-300 bg-red-50 px-1.5 py-1 text-red-900 dark:border-red-800 dark:bg-red-950 dark:text-red-100"
                          >
                            {!ward && <span className="block">{names[need.location]}</span>}
                            <b>
                              {names[need.shift]} {need.planned}/{need.minimum}
                            </b>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <span className="text-muted-foreground">{t("Enough")}</span>
                    )}
                  </td>
                ))}
              </tr>
            )}
            {staff.map((person) => {
              const own = data.duties.filter((d) => d.user.id === person.id);
              return (
                <tr key={person.id} className="border-b align-top last:border-b-0">
                  <th scope="row" className="sticky left-0 z-10 bg-card p-2 text-left font-medium [overflow-wrap:anywhere]">
                    {person.name}
                    <span className="block text-xs font-normal text-muted-foreground">
                      {person.jobs.join(", ")}
                      {own.length > 0 && ` · ${t("{{number}} hours", { number: hours(own) })}`}
                    </span>
                  </th>
                  {days.map((day) => {
                    const away = data.leave.find(
                      (l) => l.user === person.id && l.first <= day && day <= l.last,
                    );
                    return (
                      <td key={day} className="border-l p-1">
                        <div className="flex flex-col gap-1">
                          {away && (
                            <span className="rounded border border-strong-border bg-muted-background px-1.5 py-1 text-xs">
                              {away.status === "approved"
                                ? t("On leave")
                                : t("Asked for leave")}
                            </span>
                          )}
                          {own
                            .filter((duty) => duty.day === day)
                            .map((duty) => {
                              const box = cn(
                                "block w-full rounded border px-1.5 py-1 text-left text-xs",
                                colorOf(duty.color),
                                !duty.published && "border-2 border-dashed",
                                !inWard(duty.location?.id) && "opacity-50",
                              );
                              const words = (
                                <>
                                  <b className="block">{duty.name}</b>
                                  {duty.location?.name ?? t("No ward")}
                                </>
                              );
                              const title = `${formatTime(duty.start)} – ${formatTime(duty.end)}`;
                              return manage ? (
                                <button
                                  key={duty.id}
                                  type="button"
                                  title={title}
                                  className={cn(box, "cursor-pointer outline-none hover:brightness-95 focus-visible:ring-2 focus-visible:ring-ring")}
                                  onClick={() => setCell({ person, day, duty })}
                                >
                                  {words}
                                </button>
                              ) : (
                                <span key={duty.id} title={title} className={box}>
                                  {words}
                                </span>
                              );
                            })}
                          {manage && away?.status !== "approved" && (
                            <button
                              type="button"
                              aria-label={t("Add a shift for {{name}} on {{day}}", {
                                name: person.name,
                                day: formatDay(day),
                              })}
                              className="flex h-7 w-full cursor-pointer items-center justify-center rounded text-muted-foreground outline-none hover:bg-muted-background hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
                              onClick={() => setCell({ person, day })}
                            >
                              <Plus aria-hidden className="size-4" />
                            </button>
                          )}
                        </div>
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
        {!staff.length && (
          <p className="p-8 text-center text-sm text-muted-foreground">
            {t("Nobody matches. The roster for this week may not be published yet.")}
          </p>
        )}
      </div>
      {cell && (
        <DutyDialog
          key={cell.person.id + cell.day}
          cell={cell}
          week={data}
          days={days}
          ward={ward === NOWHERE ? "" : ward}
          onClose={() => setCell(null)}
        />
      )}
    </>
  );
}
