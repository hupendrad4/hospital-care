import { useState } from "react";
import { toast } from "sonner";

import { Panel } from "@/components/Charts";
import { ErrorState, Labelled, Loading, Section } from "@/components/Common";
import { BankForm } from "@/components/BankForm";
import { Empty, Notice, RupeeInput, useSaved } from "@/components/Parts";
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
import { Textarea } from "@/components/ui/textarea";
import { booksPath } from "@/lib/api";
import { useApi, useBooks, useT, useWrite } from "@/lib/books";
import { formatDateTime } from "@/lib/format";
import { day, minus, money, NOTES, sumNotes } from "@/lib/money";
import type { Cash, CashFigures, Count } from "@/types";

const NOTHING = {
  byNote: true,
  notes: {} as Record<string, string>,
  other: "",
  total: "",
  explanation: "",
};
type Counting = typeof NOTHING;

export function CashBook() {
  const t = useT();
  const { facilityId, config } = useBooks();
  const [last, setLast] = useState(config.today);
  // Kept here, so a new payment arriving while someone counts does not lose the count.
  const [counting, setCounting] = useState<Counting>(NOTHING);
  const [banking, setBanking] = useState(false);
  const saved = useSaved();
  const cash = useApi<Cash>(booksPath(facilityId, `cash/?last=${last}`), {
    refetchInterval: 60_000,
  });
  const undo = useWrite(
    ({ id, reason }: { id: string; reason: string }) => ({
      path: `bank/${id}/cancel/`,
      body: { reason },
    }),
    saved,
  );
  if (cash.error)
    return <ErrorState error={cash.error} retry={() => void cash.refetch()} />;
  if (!cash.data) return <Loading />;
  const { started, open, counts, moves, first } = cash.data;
  if (!started)
    return (
      <Empty>
        {t("The cash book has not started. Set its first day and the cash in hand in Accounts settings.")}
      </Empty>
    );
  const waiting = counts.find((count) => count.status === "counted");
  return (
    <>
      {waiting && (
        <Waiting count={waiting} own={Boolean(cash.data.own_count)} />
      )}
      {!waiting && !open && (
        <Notice>
          {t("Cash is closed up to today. New cash entries go to {{day}}.", {
            day: day(first),
          })}
        </Notice>
      )}
      {open && (
        <div className="grid items-start gap-4 @4xl:grid-cols-[repeat(2,minmax(0,1fr))]">
          <Panel
            title={t("Cash that should be here")}
            hint={
              open.first === open.last
                ? day(open.last)
                : t("From {{first}} to {{last}}", {
                    first: day(open.first),
                    last: day(open.last),
                  })
            }
          >
            <Figures figures={open} refunds={open.refunds} />
          </Panel>
          {config.permissions.close && (
            <Panel title={t("Count the cash and close")}>
              <CountForm
                key={open.first}
                cash={open}
                value={counting}
                onChange={setCounting}
                last={last}
                onLast={setLast}
                onDone={() => {
                  setCounting(NOTHING);
                  setLast(config.today);
                }}
              />
            </Panel>
          )}
        </div>
      )}
      <Section
        title={t("Cash to and from the bank")}
        actions={
          config.permissions.close && (
            <Button size="sm" variant="outline" onClick={() => setBanking(true)}>
              {t("Add")}
            </Button>
          )
        }
      >
        {!moves.length && <Empty>{t("Nothing since the last closing")}</Empty>}
        <ul className="flex flex-col gap-2 text-sm">
          {moves.map((move) => (
            <li
              key={move.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-card p-3"
            >
              <div className="min-w-0 grow">
                <b>
                  {move.kind === "to_bank" ? t("Cash to bank") : t("Cash from bank")}{" "}
                  {money(move.amount)}
                </b>{" "}
                · {day(move.date)}
                {move.reference && ` · ${move.reference}`} · {move.by}
                {move.cancelled && (
                  <span className="block text-muted-foreground">
                    <b>{t("Cancelled")}</b>: {move.cancel_reason} ({move.cancelled_by})
                  </span>
                )}
              </div>
              {!move.cancelled && config.permissions.close && (
                <ReasonDialog
                  action={t("Cancel this entry")}
                  size="sm"
                  pending={undo.isPending}
                  onConfirm={(reason) => undo.mutate({ id: move.id, reason })}
                />
              )}
            </li>
          ))}
        </ul>
      </Section>
      <History counts={counts.filter((count) => count.status !== "counted")} />
      {banking && <BankForm onClose={() => setBanking(false)} />}
    </>
  );
}

function Figures({ figures, refunds = 0 }: { figures: CashFigures; refunds?: number }) {
  const t = useT();
  const rows: [string, number, string?][] = [
    [t("Cash at the start"), figures.opening],
    [
      t("Cash received from patients"),
      figures.received,
      refunds ? t("after {{amount}} given back", { amount: money(refunds) }) : undefined,
    ],
    ...(figures.late
      ? [
          [
            t("Payments changed after an earlier closing"),
            figures.late,
            t("Recorded late, for a day already closed. If this money was in that count, say so when you explain a difference."),
          ] as [string, number, string],
        ]
      : []),
    [t("Cash expenses"), -figures.spent],
    [t("Taken to the bank"), -figures.to_bank],
    [t("Brought from the bank"), figures.from_bank],
  ];
  return (
    <dl className="text-sm">
      {rows.map(([name, amount, note]) => (
        <div key={name} className="flex justify-between gap-3 py-1">
          <dt>
            {name}
            {note && <span className="block text-muted-foreground">{note}</span>}
          </dt>
          <dd className="shrink-0 tabular-nums">{money(amount || 0)}</dd>
        </div>
      ))}
      <div className="mt-1 flex justify-between gap-3 border-t pt-2 text-base font-semibold">
        <dt>{t("Should be here")}</dt>
        <dd className="shrink-0 tabular-nums">{money(figures.expected)}</dd>
      </div>
    </dl>
  );
}

function Difference({ amount }: { amount: number }) {
  const t = useT();
  if (!amount) return <span>{t("The cash is right")}</span>;
  return (
    <b className="text-destructive">
      {amount < 0
        ? t("Short by {{amount}}", { amount: money(-amount) })
        : t("Over by {{amount}}", { amount: money(amount) })}
    </b>
  );
}

function CountForm({
  cash,
  value,
  onChange,
  last,
  onLast,
  onDone,
}: {
  cash: CashFigures;
  value: Counting;
  onChange: (value: Counting) => void;
  last: string;
  onLast: (day: string) => void;
  onDone: () => void;
}) {
  const t = useT();
  const { today } = useBooks().config;
  const [asking, setAsking] = useState(false);
  const set = (change: Partial<Counting>) => onChange({ ...value, ...change });
  const filled = value.byNote
    ? Boolean(value.other) || Object.values(value.notes).some(Boolean)
    : value.total !== "";
  const counted = value.byNote
    ? sumNotes(value.notes, value.other)
    : Number(value.total || 0);
  const difference = minus(counted, cash.expected);
  const save = useWrite(
    () => ({
      path: "cash/count/",
      body: {
        last: cash.last,
        expected: cash.expected,
        explanation: value.explanation,
        ...(value.byNote
          ? {
              notes: Object.fromEntries(
                NOTES.map((note) => [note, Number(value.notes[note] || 0)]),
              ),
              other: value.other || 0,
            }
          : { total: value.total }),
      },
    }),
    () => {
      toast.success(t("Saved. Someone else must confirm it"));
      onDone();
    },
  );
  return (
    <div className="flex flex-col gap-3">
      <div className="max-w-56 min-w-40">
        <Labelled
          text={t("Close up to the end of")}
          hint={
            cash.first === cash.last ? undefined : t("All days since the last closing")
          }
        >
          {(id) => (
            <Input
              id={id}
              type="date"
              min={cash.first}
              max={today}
              value={last}
              onChange={(e) => e.target.value && onLast(e.target.value)}
            />
          )}
        </Labelled>
      </div>
      <div role="group" aria-label={t("How to count")} className="flex flex-wrap gap-2">
        {[true, false].map((byNote) => (
          <Button
            key={String(byNote)}
            size="sm"
            variant={value.byNote === byNote ? "secondary" : "ghost"}
            aria-pressed={value.byNote === byNote}
            onClick={() => set({ byNote })}
          >
            {byNote ? t("By note and coin") : t("Only the total")}
          </Button>
        ))}
      </div>
      {value.byNote ? (
        <div className="grid grid-cols-[repeat(auto-fill,minmax(6.5rem,1fr))] gap-3">
          {NOTES.map((note) => (
            <Labelled key={note} text={t("₹{{note}} ×", { note })}>
              {(id) => (
                <Input
                  id={id}
                  type="number"
                  inputMode="numeric"
                  min={0}
                  step={1}
                  value={value.notes[note] ?? ""}
                  onChange={(e) =>
                    set({ notes: { ...value.notes, [note]: e.target.value } })
                  }
                />
              )}
            </Labelled>
          ))}
          <Labelled text={t("Other, in rupees")}>
            {(id) => (
              <RupeeInput
                id={id}
                value={value.other}
                onChange={(e) => set({ other: e.target.value })}
              />
            )}
          </Labelled>
        </div>
      ) : (
        <Labelled text={t("Total cash counted")}>
          {(id) => (
            <RupeeInput
              id={id}
              value={value.total}
              onChange={(e) => set({ total: e.target.value })}
            />
          )}
        </Labelled>
      )}
      {filled && (
        <p aria-live="polite" className="text-sm">
          {t("Counted")} {money(counted)} · <Difference amount={difference} />
        </p>
      )}
      {filled && difference !== 0 && (
        <Labelled text={t("Why is it different?")}>
          {(id) => (
            <Textarea
              id={id}
              maxLength={500}
              value={value.explanation}
              onChange={(e) => set({ explanation: e.target.value })}
            />
          )}
        </Labelled>
      )}
      <div>
        <Button
          disabled={
            !filled || save.isPending || (difference !== 0 && !value.explanation.trim())
          }
          onClick={() => setAsking(true)}
        >
          {t("Close the cash")}
        </Button>
      </div>
      {asking && (
        <Dialog open onOpenChange={setAsking}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>
                {t("Close the cash up to {{day}}?", { day: day(cash.last) })}
              </DialogTitle>
              <DialogDescription>
                {t("Cash entries for these days are then locked. A second person must confirm the count.")}
              </DialogDescription>
            </DialogHeader>
            <p className="text-sm">
              {t("Counted")} {money(counted)} · <Difference amount={difference} />
            </p>
            <DialogFooter>
              <Button variant="outline" onClick={() => setAsking(false)}>
                {t("Go back")}
              </Button>
              <Button
                disabled={save.isPending}
                onClick={() => {
                  setAsking(false);
                  save.mutate(undefined);
                }}
              >
                {t("Close the cash")}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
}

function NotesCounted({ notes }: { notes: Count["notes"] }) {
  const t = useT();
  const rows = [...NOTES, "other"].filter((note) => notes[note]);
  if (!rows.length) return null;
  return (
    <p className="text-sm text-muted-foreground">
      {rows
        .map((note) =>
          note === "other"
            ? `${t("Other")} ${money(Number(notes[note]))}`
            : `₹${note} × ${notes[note]}`,
        )
        .join(", ")}
    </p>
  );
}

function useCountStep() {
  const t = useT();
  return useWrite(
    ({ path, ...body }: { path: string; reason?: string }) => ({ path, body }),
    () => toast.success(t("Saved")),
  );
}

function Waiting({ count, own }: { count: Count; own: boolean }) {
  const t = useT();
  const can = useBooks().config.permissions;
  const step = useCountStep();
  return (
    <Panel
      title={t("A count is waiting for a second person")}
      hint={t("{{name}} counted the cash up to {{day}}", {
        name: count.counted_by,
        day: day(count.last),
      })}
    >
      <div className="flex flex-col gap-3">
        <Figures figures={count} />
        <p className="text-sm">
          {t("Counted")} <b>{money(count.counted)}</b> ·{" "}
          <Difference amount={count.difference} />
          {count.explanation && <span className="block">{count.explanation}</span>}
        </p>
        <NotesCounted notes={count.notes} />
        <Changed count={count} />
        <div className="flex flex-wrap items-center gap-2">
          {own ? (
            <span className="text-sm text-muted-foreground">
              {t("Someone else must confirm your count")}
            </span>
          ) : (
            can.close && (
              <Button
                disabled={step.isPending}
                onClick={() => step.mutate({ path: `cash/${count.id}/confirm/` })}
              >
                {t("I checked the cash, confirm")}
              </Button>
            )
          )}
          {(can.close || can.manage) && (
            <ReasonDialog
              action={t("Send back and count again")}
              pending={step.isPending}
              onConfirm={(reason) =>
                step.mutate({ path: `cash/${count.id}/reopen/`, reason })
              }
            />
          )}
        </div>
      </div>
    </Panel>
  );
}

/** What was closed is never rewritten, so a later change is shown next to it. */
function Changed({ count }: { count: Count }) {
  const t = useT();
  if (!count.changed) return null;
  return (
    <Notice>
      {count.changed > 0
        ? t("After this closing, CARE's cash for these days went up by {{amount}}. It is added to the next count.", {
            amount: money(count.changed),
          })
        : t("After this closing, CARE's cash for these days went down by {{amount}}. It is taken off the next count.", {
            amount: money(-count.changed),
          })}
    </Notice>
  );
}

function History({ counts }: { counts: Count[] }) {
  const t = useT();
  const can = useBooks().config.permissions;
  const step = useCountStep();
  // Later days start from this cash, so only the latest closing can be opened.
  const latest = counts.find((count) => count.status === "confirmed")?.id;
  return (
    <Section title={t("Closed days")}>
      {!counts.length && <Empty>{t("No day is closed yet")}</Empty>}
      <ul className="flex flex-col gap-2">
        {counts.map((count) => (
          <li
            key={count.id}
            className="rounded-lg border bg-card p-3 text-sm"
          >
            <details>
              <summary className="cursor-pointer">
                <b>
                  {count.first === count.last
                    ? day(count.last)
                    : `${day(count.first)} – ${day(count.last)}`}
                </b>{" "}
                · {t("Counted")} {money(count.counted)} ·{" "}
                <Difference amount={count.difference} />{" "}
                {count.status === "reopened" && (
                  <Badge variant="secondary">{t("Opened again")}</Badge>
                )}
              </summary>
              <div className="mt-3 flex flex-col gap-2">
                <Figures figures={count} />
                {count.explanation && <p>{count.explanation}</p>}
                <NotesCounted notes={count.notes} />
                <p className="text-muted-foreground">
                  {t("Counted by {{name}}, {{time}}", {
                    name: count.counted_by,
                    time: formatDateTime(count.counted_at),
                  })}
                  {count.confirmed_by &&
                    ` · ${t("Confirmed by {{name}}", { name: count.confirmed_by })}`}
                </p>
                {count.status === "reopened" && (
                  <p>
                    {t("Opened again by {{name}}: {{reason}}", {
                      name: count.reopened_by,
                      reason: count.reopen_reason,
                    })}
                  </p>
                )}
              </div>
            </details>
            {count.status === "confirmed" && <Changed count={count} />}
            {count.id === latest && can.manage && (
              <div className="mt-2">
                <ReasonDialog
                  action={t("Open this day again")}
                  size="sm"
                  pending={step.isPending}
                  onConfirm={(reason) =>
                    step.mutate({ path: `cash/${count.id}/reopen/`, reason })
                  }
                />
              </div>
            )}
          </li>
        ))}
      </ul>
    </Section>
  );
}
