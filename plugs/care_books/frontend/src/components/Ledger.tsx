import { Download } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Panel, Tile, Tiles } from "@/components/Charts";
import { Choice, ErrorState, Labelled, Loading } from "@/components/Common";
import { Table } from "@/components/Gst";
import { Empty, Notice, RupeeInput } from "@/components/Parts";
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
import { booksPath, request } from "@/lib/api";
import { useApi, useBooks, useT, useWrite } from "@/lib/books";
import { formatDateTime } from "@/lib/format";
import { day, download, money, monthTitle, recentMonths } from "@/lib/money";
import { ACCOUNTS, GROUPS } from "@/lib/names";
import type { Account, AccountLines, ChangedMonth, Entries, Ledger as Data } from "@/types";

type Group = Account["group"];
const sum = (rows: Account[], read: (row: Account) => number) =>
  Math.round(rows.reduce((total, row) => total + read(row), 0) * 100) / 100;
const moved = (row: Account) => row.debit - row.credit;

/** Full accounts: worked out from bills, payments, expenses and payslips. */
export function Ledger() {
  const t = useT();
  const { facilityId, config } = useBooks();
  const year = Number(config.today.slice(0, 4)) - (config.today.slice(5, 7) < "04" ? 1 : 0);
  const [dates, setDates] = useState({ first: `${year}-04-01`, last: config.today });
  const [part, setPart] = useState<"profit" | "balance" | "trial" | "typed" | "months">(
    "profit",
  );
  const [account, setAccount] = useState<Account | null>(null);
  const query = new URLSearchParams(dates);
  const list = useApi<Data>(booksPath(facilityId, `ledger/?${query}`));
  const journal = async () => {
    try {
      const found = await request<{ file: string; csv: string }>(
        booksPath(facilityId, `ledger/journal/?${query}`),
      );
      download(found.file, found.csv);
    } catch (error) {
      toast.error((error as Error).message);
    }
  };
  const parts = {
    profit: t("Profit and loss"),
    balance: t("What we own and owe"),
    trial: t("All accounts"),
    typed: t("Accountant's entries"),
    months: t("Closed months"),
  };
  const data = list.data;
  if (account)
    return (
      <OneAccount account={account} dates={dates} onClose={() => setAccount(null)} />
    );
  return (
    <>
      <div className="flex flex-wrap items-end gap-3">
        {(["first", "last"] as const).map((key) => (
          <div key={key} className="max-w-56 min-w-40">
            <Labelled text={key === "first" ? t("From") : t("To")}>
              {(id) => (
                <Input
                  id={id}
                  type="date"
                  max={config.today}
                  value={dates[key]}
                  onChange={(event) => {
                    const value = event.target.value;
                    if (!value) return;
                    const next = { ...dates, [key]: value };
                    if (next.first > next.last) next.first = next.last = value;
                    setDates(next);
                  }}
                />
              )}
            </Labelled>
          </div>
        ))}
        <Button variant="outline" onClick={() => void journal()}>
          <Download aria-hidden />
          {t("Journal for the accountant (CSV)")}
        </Button>
      </div>
      <div role="group" aria-label={t("View")} className="flex flex-wrap gap-2">
        {(Object.keys(parts) as (keyof typeof parts)[]).map((key) => (
          <Button
            key={key}
            size="sm"
            variant={part === key ? "default" : "outline"}
            aria-pressed={part === key}
            onClick={() => setPart(key)}
          >
            {parts[key]}
          </Button>
        ))}
      </div>
      {list.error ? (
        <ErrorState error={list.error} retry={() => void list.refetch()} />
      ) : !data ? (
        <Loading />
      ) : (
        <>
          {data.starts > dates.first && (
            <p className="text-sm text-muted-foreground">
              {t("The accounts start on {{date}}, the first day of the cash book. What was open before is in the opening balance.", {
                date: day(data.starts),
              })}
            </p>
          )}
          {part === "profit" && <Profit data={data} onOpen={setAccount} />}
          {part === "balance" && <Balance data={data} onOpen={setAccount} />}
          {part === "trial" && <Trial data={data} onOpen={setAccount} />}
          {part === "typed" && <Typed dates={dates} />}
          {part === "months" && <Months data={data} />}
        </>
      )}
    </>
  );
}

function useName() {
  const t = useT();
  return (row: { name: string; key?: string; built_in?: boolean }) =>
    row.key && ACCOUNTS[row.key]
      ? t(ACCOUNTS[row.key])
      : row.built_in || row.name === "Other bills"
        ? t(row.name)
        : row.name;
}

function Block({
  title,
  rows,
  read,
  total,
  onOpen,
}: {
  title: string;
  rows: Account[];
  read: (row: Account) => number;
  total: string;
  onOpen: (row: Account) => void;
}) {
  const t = useT();
  const name = useName();
  const shown = rows.filter((row) => Math.abs(read(row)) >= 0.005);
  return (
    <Panel title={title}>
      {shown.length ? (
        <Table
          head={[t("Account"), t("Rupees")]}
          rows={[
            ...shown.map((row) => [
              <button
                key={row.key}
                type="button"
                className="text-left underline underline-offset-2"
                onClick={() => onOpen(row)}
              >
                {name(row)}
              </button>,
              money(read(row)),
            ]),
            [<b key="total">{total}</b>, <b key="sum">{money(sum(shown, read))}</b>],
          ]}
        />
      ) : (
        <Empty>{t("Nothing on these dates.")}</Empty>
      )}
    </Panel>
  );
}

const of = (data: Data, ...groups: Group[]) =>
  data.accounts.filter((row) => groups.includes(row.group));

function Profit({ data, onOpen }: { data: Data; onOpen: (row: Account) => void }) {
  const t = useT();
  const income = of(data, "income");
  const costs = of(data, "expense");
  const profit = -sum([...income, ...costs], moved);
  return (
    <>
      <Tiles>
        <Tile
          label={profit < 0 ? t("Loss") : t("Profit")}
          value={money(Math.abs(profit))}
          note={t("Income less costs, before the hospital's own income tax")}
        />
        <Tile
          label={t("Billed")}
          value={money(-sum(income, moved))}
          note={t("Counts on the day of the bill, also when not paid yet")}
        />
        <Tile
          label={t("Money received")}
          value={money(data.received)}
          note={t("What really came in on these dates")}
        />
      </Tiles>
      <div className="grid gap-4 @4xl:grid-cols-[repeat(2,minmax(0,1fr))]">
        <Block
          title={t("Income")}
          rows={income}
          read={(row) => -moved(row)}
          total={t("Total income")}
          onOpen={onOpen}
        />
        <Block
          title={t("Costs")}
          rows={costs}
          read={moved}
          total={t("Total costs")}
          onOpen={onOpen}
        />
      </div>
    </>
  );
}

function Balance({ data, onOpen }: { data: Data; onOpen: (row: Account) => void }) {
  const t = useT();
  const closing = (row: Account) => row.closing;
  const owed = of(data, "liability");
  const capital = of(data, "capital");
  const profit = -sum(of(data, "income", "expense"), closing);
  const assets = of(data, "asset");
  const other =
    Math.round((-sum(owed, closing) - sum(capital, closing) + profit) * 100) / 100;
  return (
    <>
      <p className="text-sm">{t("On {{date}}", { date: day(data.last) })}</p>
      <div className="grid gap-4 @4xl:grid-cols-[repeat(2,minmax(0,1fr))]">
        <Block
          title={t("What we own")}
          rows={assets}
          read={closing}
          total={t("Total")}
          onOpen={onOpen}
        />
        <div className="flex flex-col gap-4">
          <Block
            title={t("What we owe")}
            rows={owed}
            read={(row) => -row.closing}
            total={t("Total")}
            onOpen={onOpen}
          />
          <Panel title={t("The owner's part")}>
            <Table
              head={[t("Account"), t("Rupees")]}
              rows={[
                ...capital.map((row) => [
                  <button
                    key={row.key}
                    type="button"
                    className="text-left underline underline-offset-2"
                    onClick={() => onOpen(row)}
                  >
                    {ACCOUNTS[row.key] ? t(ACCOUNTS[row.key]) : row.name}
                  </button>,
                  money(-row.closing),
                ]),
                [t("Profit since the accounts started"), money(profit)],
                [
                  <b key="t">{t("What we owe and the owner's part together")}</b>,
                  <b key="s">{money(other)}</b>,
                ],
              ]}
            />
          </Panel>
        </div>
      </div>
      {Math.abs(sum(assets, closing) - other) >= 0.01 && (
        <Notice>{t("The two sides are not the same. Tell the person who looks after this program.")}</Notice>
      )}
    </>
  );
}

function Trial({ data, onOpen }: { data: Data; onOpen: (row: Account) => void }) {
  const t = useT();
  const name = useName();
  const side = (value: number) =>
    Math.abs(value) < 0.005
      ? "–"
      : `${money(Math.abs(value))} ${value > 0 ? t("Dr") : t("Cr")}`;
  return (
    <Panel
      title={t("All accounts")}
      hint={t("The trial balance. Dr is debit and Cr is credit. All debits and all credits are the same in total.")}
    >
      <Table
        head={[t("Account"), t("Before"), t("Debit"), t("Credit"), t("Now")]}
        rows={[
          ...data.accounts.map((row) => [
            <button
              key={row.key}
              type="button"
              className="text-left"
              onClick={() => onOpen(row)}
            >
              <span className="underline underline-offset-2">{name(row)}</span>
              <span className="block text-muted-foreground">{t(GROUPS[row.group])}</span>
            </button>,
            side(row.opening),
            row.debit ? money(row.debit) : "–",
            row.credit ? money(row.credit) : "–",
            side(row.closing),
          ]),
          [
            <b key="t">{t("Total")}</b>,
            "",
            <b key="d">{money(sum(data.accounts, (row) => row.debit))}</b>,
            <b key="c">{money(sum(data.accounts, (row) => row.credit))}</b>,
            "",
          ],
        ]}
      />
    </Panel>
  );
}

function OneAccount({
  account,
  dates,
  onClose,
}: {
  account: Account;
  dates: { first: string; last: string };
  onClose: () => void;
}) {
  const t = useT();
  const name = useName();
  const { facilityId } = useBooks();
  const list = useApi<AccountLines>(
    booksPath(
      facilityId,
      `ledger/account/?${new URLSearchParams({ ...dates, key: account.key })}`,
    ),
  );
  return (
    <>
      <Button variant="outline" className="self-start" onClick={onClose}>
        {t("Go back")}
      </Button>
      <Panel
        title={name(account)}
        hint={t("{{first}} to {{last}}", { first: day(dates.first), last: day(dates.last) })}
      >
        {list.error ? (
          <ErrorState error={list.error} retry={() => void list.refetch()} />
        ) : !list.data ? (
          <Loading />
        ) : (
          <>
            {list.data.more && <Notice>{t("Only the last lines are shown. Choose fewer days to see all.")}</Notice>}
            <Table
              head={[t("Date"), t("What"), t("Debit"), t("Credit"), t("Balance")]}
              rows={[
                ["", t("Before"), "", "", money(list.data.opening)],
                ...list.data.lines.map((line) => [
                  <span key="d" className="whitespace-nowrap">{day(line.date)}</span>,
                  [line.kind === "typed" ? line.note : t(line.note), line.ref]
                    .filter(Boolean)
                    .join(" · "),
                  line.amount > 0 ? money(line.amount) : "",
                  line.amount < 0 ? money(-line.amount) : "",
                  money(line.balance),
                ]),
              ]}
            />
          </>
        )}
      </Panel>
    </>
  );
}

function Typed({ dates }: { dates: { first: string; last: string } }) {
  const t = useT();
  const { facilityId, config } = useBooks();
  const can = config.permissions.manage;
  const [open, setOpen] = useState(false);
  const list = useApi<Entries>(
    booksPath(facilityId, `ledger-entries/?${new URLSearchParams(dates)}`),
  );
  const cancel = useWrite(
    ({ id, reason }: { id: string; reason: string }) => ({
      path: `ledger-entries/${id}/cancel/`,
      body: { reason },
    }),
    () => toast.success(t("Cancelled")),
  );
  if (list.error)
    return <ErrorState error={list.error} retry={() => void list.refetch()} />;
  if (!list.data) return <Loading />;
  const { entries } = list.data;
  return (
    <Panel
      title={t("Accountant's entries")}
      hint={t("Only for what is not in the program: opening balances, a loan, wear of equipment, money from the payment company. Bills, payments, expenses and salaries make their own entries.")}
    >
      {!can && (
        <p className="mb-3 text-sm text-muted-foreground">
          {t("Only an administrator can change this.")}
        </p>
      )}
      {can && (
        <Button className="mb-3" onClick={() => setOpen(true)}>
          {t("New entry")}
        </Button>
      )}
      {entries.length ? (
        <ul className="flex flex-col gap-3">
          {entries.map((entry) => (
            <li key={entry.id} className="rounded-lg border p-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <b className="font-semibold">
                  {day(entry.date)}: {entry.note}
                </b>
                {entry.cancelled ? (
                  <Badge variant="secondary">{t("Cancelled")}</Badge>
                ) : (
                  can && (
                    <ReasonDialog
                      action={t("Cancel entry")}
                      pending={cancel.isPending}
                      onConfirm={(reason) => cancel.mutate({ id: entry.id, reason })}
                    />
                  )
                )}
              </div>
              {entry.lines.map((line) => (
                <p key={line.name}>
                  {line.name}: {money(Math.abs(line.amount))}{" "}
                  {line.amount > 0 ? t("Dr") : t("Cr")}
                </p>
              ))}
              <p className="text-muted-foreground">
                {t("by {{name}}", { name: entry.by ?? "–" })}
                {entry.cancelled &&
                  ` · ${t("cancelled by {{name}}: {{reason}}", {
                    name: entry.cancelled_by ?? "–",
                    reason: entry.cancel_reason,
                  })}`}
              </p>
            </li>
          ))}
        </ul>
      ) : (
        <Empty>{t("No entries on these dates.")}</Empty>
      )}
      {open && <EntryDialog accounts={list.data.accounts} onClose={() => setOpen(false)} />}
    </Panel>
  );
}

function EntryDialog({
  accounts,
  onClose,
}: {
  accounts: Entries["accounts"];
  onClose: () => void;
}) {
  const t = useT();
  const name = useName();
  const { config } = useBooks();
  const blank = { account: "", debit: "", credit: "" };
  const [date, setDate] = useState(config.today);
  const [note, setNote] = useState("");
  const [lines, setLines] = useState([blank, blank]);
  const [fresh, setFresh] = useState({ name: "", group: "liability" });
  const save = useWrite(
    (body: object) => ({ path: "ledger-entries/", body }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  const add = useWrite(
    (body: object) => ({ path: "ledger-accounts/", body }),
    () => {
      toast.success(t("Saved"));
      setFresh({ ...fresh, name: "" });
    },
  );
  const set = (index: number, change: Partial<typeof blank>) =>
    setLines(lines.map((line, i) => (i === index ? { ...line, ...change } : line)));
  const used = lines.filter((line) => line.account && (line.debit || line.credit));
  const total = (key: "debit" | "credit") =>
    Math.round(used.reduce((all, line) => all + Number(line[key] || 0), 0) * 100);
  const options = Object.fromEntries(
    accounts.map((row) => [row.key, name({ ...row, built_in: !row.key.includes(":") })]),
  );
  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("New entry")}</DialogTitle>
          <DialogDescription>
            {t("For your accountant. Debit and credit must be the same in total.")}
          </DialogDescription>
        </DialogHeader>
        <div className="flex max-h-[60vh] flex-col gap-4 overflow-y-auto p-1">
          <Labelled text={t("Date")}>
            {(id) => (
              <Input
                id={id}
                type="date"
                max={config.today}
                value={date}
                onChange={(event) => setDate(event.target.value)}
              />
            )}
          </Labelled>
          <Labelled text={t("What is it for?")}>
            {(id) => (
              <Input
                id={id}
                maxLength={500}
                value={note}
                onChange={(event) => setNote(event.target.value)}
              />
            )}
          </Labelled>
          {lines.map((line, index) => (
            <fieldset key={index} className="grid grid-cols-2 gap-2 rounded-lg border p-3">
              <legend className="px-1 text-sm">{t("Line {{number}}", { number: index + 1 })}</legend>
              <div className="col-span-2">
                <Labelled text={t("Account")}>
                  {(id) => (
                    <Choice
                      id={id}
                      value={line.account}
                      onChange={(account) => set(index, { account })}
                      options={options}
                    />
                  )}
                </Labelled>
              </div>
              <Labelled text={t("Debit")}>
                {(id) => (
                  <RupeeInput
                    id={id}
                    value={line.debit}
                    onChange={(event) => set(index, { debit: event.target.value, credit: "" })}
                  />
                )}
              </Labelled>
              <Labelled text={t("Credit")}>
                {(id) => (
                  <RupeeInput
                    id={id}
                    value={line.credit}
                    onChange={(event) => set(index, { credit: event.target.value, debit: "" })}
                  />
                )}
              </Labelled>
            </fieldset>
          ))}
          <Button variant="outline" onClick={() => setLines([...lines, blank])}>
            {t("Add a line")}
          </Button>
          <fieldset className="grid grid-cols-2 gap-2 rounded-lg border p-3">
            <legend className="px-1 text-sm">{t("Account not in the list?")}</legend>
            <Labelled text={t("Name")}>
              {(id) => (
                <Input
                  id={id}
                  maxLength={60}
                  value={fresh.name}
                  onChange={(event) => setFresh({ ...fresh, name: event.target.value })}
                />
              )}
            </Labelled>
            <Labelled text={t("Kind")}>
              {(id) => (
                <Choice
                  id={id}
                  value={fresh.group}
                  onChange={(group) => setFresh({ ...fresh, group })}
                  options={Object.fromEntries(
                    Object.entries(GROUPS).map(([key, text]) => [key, t(text)]),
                  )}
                />
              )}
            </Labelled>
            <Button
              size="sm"
              variant="outline"
              className="justify-self-start"
              disabled={!fresh.name.trim() || add.isPending}
              onClick={() => add.mutate(fresh)}
            >
              {t("Add account")}
            </Button>
          </fieldset>
        </div>
        <DialogFooter>
          <span className="mr-auto self-center text-sm">
            {t("Debit {{debit}}, credit {{credit}}", {
              debit: money(total("debit") / 100),
              credit: money(total("credit") / 100),
            })}
          </span>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={
              save.isPending ||
              !note.trim() ||
              used.length < 2 ||
              total("debit") !== total("credit")
            }
            onClick={() =>
              save.mutate({
                date,
                note,
                lines: used.map((line) => ({
                  account: line.account,
                  debit: line.debit || 0,
                  credit: line.credit || 0,
                })),
              })
            }
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Months({ data }: { data: Data }) {
  const t = useT();
  const { config } = useBooks();
  const can = config.permissions.manage;
  const months = recentMonths(config.today).slice(1, 13);
  const live = data.months.filter((row) => !row.reopened_at);
  const free = months.filter(
    (month) =>
      month >= data.starts.slice(0, 7) && !live.some((row) => row.month === month),
  );
  const [month, setMonth] = useState("");
  const close = useWrite(
    (body: object) => ({ path: "ledger/close-month/", body }),
    () => {
      toast.success(t("Saved"));
      setMonth("");
    },
  );
  return (
    <Panel
      title={t("Closed months")}
      hint={t("Close a month when you give it to the accountant. The figures are kept, and you see here if a bill of that month changes later.")}
    >
      {!can && (
        <p className="mb-3 text-sm text-muted-foreground">
          {t("Only an administrator can change this.")}
        </p>
      )}
      {can && free.length > 0 && (
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <div className="min-w-48">
            <Labelled text={t("Month")}>
              {(id) => (
                <Choice
                  id={id}
                  value={month}
                  onChange={setMonth}
                  options={Object.fromEntries(free.map((name) => [name, monthTitle(name)]))}
                />
              )}
            </Labelled>
          </div>
          <Button disabled={!month || close.isPending} onClick={() => close.mutate({ month })}>
            {t("Close this month")}
          </Button>
        </div>
      )}
      {data.months.length ? (
        <ul className="flex flex-col gap-3">
          {data.months.map((row) => (
            <ClosedMonth key={`${row.month}-${row.at}`} row={row} />
          ))}
        </ul>
      ) : (
        <Empty>{t("No month is closed yet.")}</Empty>
      )}
    </Panel>
  );
}

function ClosedMonth({ row }: { row: Data["months"][number] }) {
  const t = useT();
  const name = useName();
  const { facilityId, config } = useBooks();
  const open = !!row.reopened_at;
  const changed = useApi<ChangedMonth>(
    booksPath(facilityId, `ledger/changed/?month=${row.month}`),
    { enabled: !open },
  );
  const reopen = useWrite(
    (reason: string) => ({
      path: "ledger/reopen-month/",
      body: { month: row.month, reason },
    }),
    () => toast.success(t("The month is open again")),
  );
  const found = changed.data;
  return (
    <li className="flex flex-col gap-2 rounded-lg border p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>
          <b className="font-semibold">{monthTitle(row.month)}</b>{" "}
          {t("closed by {{name}}, {{date}}", {
            name: row.by ?? "–",
            date: formatDateTime(row.at),
          })}
        </span>
        {!open && config.permissions.manage && (
          <ReasonDialog
            action={t("Reopen month")}
            pending={reopen.isPending}
            onConfirm={(reason) => reopen.mutate(reason)}
          />
        )}
      </div>
      {open ? (
        <span className="text-muted-foreground">
          {t("Reopened by {{name}}: {{reason}}", {
            name: row.reopened_by ?? "–",
            reason: row.reopen_reason,
          })}
        </span>
      ) : !found ? null : found.accounts.length || found.gst ? (
        <Notice>
          <p>{t("Changed since it was closed. Tell your accountant:")}</p>
          <ul>
            {found.accounts.map((item) => (
              <li key={item.name}>
                {name(item)}: {money(Math.abs(item.then))} → {money(Math.abs(item.now))}
              </li>
            ))}
            {found.gst && (
              <li>
                {t("GST taken on bills")}: {money(Number(row.gst.tax))} →{" "}
                {money(Number(found.gst.tax))}
              </li>
            )}
          </ul>
        </Notice>
      ) : (
        <Badge variant="green">{t("Nothing has changed since")}</Badge>
      )}
    </li>
  );
}
