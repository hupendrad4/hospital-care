import { Download } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Panel, Tile, Tiles } from "@/components/Charts";
import { Choice, ErrorState, Labelled, Loading } from "@/components/Common";
import { MonthChoice } from "@/components/Month";
import { Empty, Notice } from "@/components/Parts";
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
import { download, money } from "@/lib/money";
import type { GstItem, GstMonth } from "@/types";

const label = (text: string) => text;
const TREATMENTS: Record<string, string> = {
  taxed: label("Taxed"),
  exempt: label("Exempt"),
  nil: label("Nil rated"),
};
const RATES = ["5", "12", "18", "28", "40"];

export function Gst() {
  const t = useT();
  const { config } = useBooks();
  const [part, setPart] = useState<"month" | "items">("month");
  return (
    <>
      <Notice>
        {t("Treatment has no GST. Medicines sold at the counter, and rooms above ₹5,000 a day outside intensive care, usually have. Your accountant decides for each item, and files the returns with the files from here.")}
      </Notice>
      <Registration />
      <div role="group" aria-label={t("View")} className="flex flex-wrap gap-2">
        {(["month", "items"] as const).map((key) => (
          <Button
            key={key}
            size="sm"
            variant={part === key ? "default" : "outline"}
            aria-pressed={part === key}
            onClick={() => setPart(key)}
          >
            {key === "month" ? t("GST of a month") : t("Tax on our prices")}
          </Button>
        ))}
      </div>
      {part === "month" ? <GstOfMonth key={config.gstin} /> : <Items />}
    </>
  );
}

function Registration() {
  const t = useT();
  const { config } = useBooks();
  const [gstin, setGstin] = useState(config.gstin);
  const save = useWrite(
    () => ({ path: "gst/registration/", body: { gstin } }),
    () => toast.success(t("Saved")),
  );
  const can = config.permissions.manage;
  return (
    <Panel title={t("GST number of the hospital")}>
      <div className="flex flex-wrap items-end gap-3">
        <div className="max-w-80 min-w-56 grow">
          <Labelled
            text={t("GSTIN")}
            hint={t("Empty if the hospital is not registered. Then no GST may be taken.")}
          >
            {(id) => (
              <Input
                id={id}
                maxLength={15}
                autoComplete="off"
                disabled={!can}
                value={gstin}
                onChange={(event) => setGstin(event.target.value.toUpperCase())}
              />
            )}
          </Labelled>
        </div>
        {can && (
          <Button
            disabled={gstin === config.gstin || save.isPending}
            onClick={() => save.mutate(undefined)}
          >
            {t("Save")}
          </Button>
        )}
      </div>
      {!can && (
        <p className="text-sm text-muted-foreground">
          {t("Only an administrator can change this.")}
        </p>
      )}
    </Panel>
  );
}

function GstOfMonth() {
  const t = useT();
  const { facilityId, config } = useBooks();
  const [month, setMonth] = useState(config.today.slice(0, 7));
  const [busy, setBusy] = useState(false);
  const list = useApi<GstMonth>(booksPath(facilityId, `gst/?month=${month}`));
  const files = async () => {
    setBusy(true);
    try {
      const found = await request<{ files: { file: string; csv: string }[] }>(
        booksPath(facilityId, `gst/files/?month=${month}`),
      );
      for (const { file, csv } of found.files) download(file, csv);
    } catch (error) {
      toast.error((error as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const data = list.data;
  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <MonthChoice month={month} onChange={setMonth} />
        <Button disabled={busy || !data} onClick={() => void files()}>
          <Download aria-hidden />
          {t("Files for the accountant")}
        </Button>
      </div>
      {list.error ? (
        <ErrorState error={list.error} retry={() => void list.refetch()} />
      ) : !data ? (
        <Loading />
      ) : (
        <>
          <Tiles>
            <Tile
              label={t("Billed, without tax")}
              value={money(data.totals.value)}
              note={t("{{amount}} of it has no GST", { amount: money(data.totals.exempt) })}
            />
            <Tile
              label={t("GST taken on bills")}
              value={money(data.totals.tax)}
              note={t("Central {{first}}, state {{second}}", {
                first: money(data.totals.cgst),
                second: money(data.totals.sgst),
              })}
            />
            <Tile
              label={t("GST on purchases you can use")}
              value={money(
                data.credit.full + data.credit.shared - data.credit.given_back,
              )}
              note={t("{{amount}} is lost, because treatment has no GST", {
                amount: money(data.credit.given_back),
              })}
            />
            <Tile
              label={data.to_pay < 0 ? t("GST left for later months") : t("GST to pay")}
              value={money(Math.abs(data.to_pay))}
              note={t("Before anything left from earlier months")}
            />
          </Tiles>
          {!data.gstin && (
            <Notice>{t("No GSTIN is entered, so this is only for information.")}</Notice>
          )}
          {data.unsorted.length > 0 && (
            <Notice>
              {t("Nobody has said yet how these are taxed. They count as exempt: {{names}}. Set them under Tax on our prices.", {
                names: data.unsorted
                  .slice(0, 6)
                  .map((row) => row.title || t("bills without a price from the list"))
                  .join(", "),
              })}
            </Notice>
          )}
          {data.not_claimed.length > 0 && (
            <Notice>
              {t("GST not used, because the bill number or the supplier's GSTIN is missing: {{bills}}", {
                bills: data.not_claimed
                  .map((row) => `E-${row.number} ${row.supplier} (${money(row.tax)})`)
                  .join(", "),
              })}
            </Notice>
          )}
          {data.gstin && data.bills.wrong_numbers > 0 && (
            <Notice>
              {t("GST allows bill numbers of at most 16 letters, digits, - and /. {{number}} bills are different, such as {{example}}. Change the bill number in the hospital's settings for new bills.", {
                number: data.bills.wrong_numbers,
                example: data.bills.wrong_example || "–",
              })}
            </Notice>
          )}
          <Panel title={t("Bills by kind of tax")}>
            {data.sales.length ? (
              <Table
                head={[t("Kind"), t("Rate"), t("Without tax"), t("Central GST"), t("State GST")]}
                rows={data.sales.map((row) => [
                  `${t(TREATMENTS[row.treatment])}${row.refund ? ` (${t("given back")})` : ""}`,
                  `${row.rate}%`,
                  money(row.value),
                  money(row.cgst),
                  money(row.sgst),
                ])}
              />
            ) : (
              <Empty>{t("No bills in this month.")}</Empty>
            )}
          </Panel>
          <Panel title={t("Bill numbers used")}>
            <ul className="flex flex-col gap-1 text-sm">
              {(["bills", "refunds"] as const).map((key) => {
                const row = data.bills[key];
                return (
                  row && (
                    <li key={key}>
                      <b>{key === "bills" ? t("Bills") : t("Refund bills")}</b>:{" "}
                      {t("{{first}} to {{last}}, {{count}} made, {{cancelled}} cancelled", {
                        first: row.first || "–",
                        last: row.last || "–",
                        count: row.count,
                        cancelled: row.cancelled,
                      })}
                    </li>
                  )
                );
              })}
            </ul>
          </Panel>
        </>
      )}
    </>
  );
}

export function Table({
  head,
  rows,
}: {
  head: string[];
  rows: React.ReactNode[][];
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b">
            {head.map((name, i) => (
              <th
                key={name || i}
                scope="col"
                className={`p-2 font-medium ${i ? "text-right" : "text-left"}`}
              >
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-b last:border-b-0">
              {row.map((cell, j) => (
                <td
                  key={j}
                  className={`p-2 ${j ? "text-right whitespace-nowrap" : "text-left"}`}
                >
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Items() {
  const t = useT();
  const { facilityId, config } = useBooks();
  const can = config.permissions.manage;
  const list = useApi<{ items: GstItem[] }>(booksPath(facilityId, "gst/items/"));
  const [category, setCategory] = useState("");
  const [text, setText] = useState("");
  const [chosen, setChosen] = useState<string[]>([]);
  const [open, setOpen] = useState(false);
  if (list.error)
    return <ErrorState error={list.error} retry={() => void list.refetch()} />;
  if (!list.data) return <Loading />;
  const { items } = list.data;
  const names = [...new Set(items.map((item) => item.category))].sort();
  const shown = items.filter(
    (item) =>
      (!category || item.category === category) &&
      item.title.toLowerCase().includes(text.trim().toLowerCase()),
  );
  const all = shown.length > 0 && shown.every((item) => chosen.includes(item.id));
  const pick = (ids: string[], on: boolean) =>
    setChosen(on ? [...new Set([...chosen, ...ids])] : chosen.filter((id) => !ids.includes(id)));
  return (
    <Panel
      title={t("Tax on our prices")}
      hint={t("Choose items and set their tax together. Only new charges change. Bills already made stay as they are.")}
    >
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <div className="max-w-64 min-w-44 grow">
          <Labelled text={t("Search")}>
            {(id) => (
              <Input id={id} value={text} onChange={(event) => setText(event.target.value)} />
            )}
          </Labelled>
        </div>
        <div className="max-w-64 min-w-44 grow">
          <Labelled text={t("Category")}>
            {(id) => (
              <Choice
                id={id}
                value={category}
                onChange={setCategory}
                none={t("All")}
                options={Object.fromEntries(names.filter(Boolean).map((name) => [name, name]))}
              />
            )}
          </Labelled>
        </div>
        {can && (
          <Button disabled={!chosen.length} onClick={() => setOpen(true)}>
            {t("Set tax for {{number}} items", { number: chosen.length })}
          </Button>
        )}
      </div>
      <Table
        head={[t("Item"), t("Price"), t("Tax"), t("Patient pays")]}
        rows={[
          ...(can && shown.length
            ? [
                [
                  <label key="all" className="flex items-center gap-2 font-medium">
                    <input
                      type="checkbox"
                      className="size-4 accent-primary-700"
                      checked={all}
                      onChange={(event) =>
                        pick(
                          shown.map((item) => item.id),
                          event.target.checked,
                        )
                      }
                    />
                    {t("All {{number}} shown", { number: shown.length })}
                  </label>,
                  "",
                  "",
                  "",
                ],
              ]
            : []),
          ...shown.map((item) => [
            <label key={item.id} className="flex items-center gap-2">
              {can && (
                <input
                  type="checkbox"
                  className="size-4 shrink-0 accent-primary-700"
                  checked={chosen.includes(item.id)}
                  onChange={(event) => pick([item.id], event.target.checked)}
                />
              )}
              <span>
                {item.title}
                <span className="block text-muted-foreground">
                  {[item.category, item.code].filter(Boolean).join(" · ")}
                </span>
              </span>
            </label>,
            item.price === null ? "–" : money(item.price),
            item.rate ? (
              <>
                {item.rate}%
                {item.not_admitted && (
                  <span className="block text-muted-foreground">
                    {t("not for admitted patients")}
                  </span>
                )}
              </>
            ) : item.treatment ? (
              t(TREATMENTS[item.treatment])
            ) : (
              <Badge variant="yellow">{t("Not set")}</Badge>
            ),
            item.total === null ? "–" : money(item.total),
          ]),
        ]}
      />
      {open && (
        <TaxDialog
          ids={chosen}
          onClose={(done) => {
            setOpen(false);
            if (done) setChosen([]);
          }}
        />
      )}
    </Panel>
  );
}

function TaxDialog({
  ids,
  onClose,
}: {
  ids: string[];
  onClose: (done: boolean) => void;
}) {
  const t = useT();
  const { config } = useBooks();
  const [draft, setDraft] = useState({
    treatment: "exempt",
    rate: "5",
    code: "",
    not_admitted: true,
    same_total: true,
  });
  const set = (change: Partial<typeof draft>) => setDraft({ ...draft, ...change });
  const taxed = draft.treatment === "taxed";
  const save = useWrite(
    (body: object) => ({ path: "gst/items/", body }),
    () => {
      toast.success(t("Saved"));
      onClose(true);
    },
  );
  const tick = (key: "not_admitted" | "same_total", text: string) => (
    <label className="flex items-start gap-2 text-sm">
      <input
        type="checkbox"
        className="mt-0.5 size-4 shrink-0 accent-primary-700"
        checked={draft[key]}
        onChange={(event) => set({ [key]: event.target.checked })}
      />
      {text}
    </label>
  );
  return (
    <Dialog open onOpenChange={(next) => !next && onClose(false)}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("Set tax for {{number}} items", { number: ids.length })}</DialogTitle>
          <DialogDescription>
            {t("Ask your accountant which rate is right.")}
          </DialogDescription>
        </DialogHeader>
        <Labelled text={t("Kind of tax")}>
          {(id) => (
            <Choice
              id={id}
              value={draft.treatment}
              onChange={(treatment) => set({ treatment })}
              options={{
                exempt: t("Exempt: treatment and care"),
                taxed: t("Taxed: a GST rate"),
                nil: t("Nil rated: a rate of 0%"),
              }}
            />
          )}
        </Labelled>
        {taxed && !config.gstin && (
          <Notice>{t("Enter the GSTIN of the hospital first.")}</Notice>
        )}
        {taxed && (
          <>
            <Labelled text={t("Rate")}>
              {(id) => (
                <Choice
                  id={id}
                  value={draft.rate}
                  onChange={(rate) => set({ rate })}
                  options={Object.fromEntries(RATES.map((rate) => [rate, `${rate}%`]))}
                />
              )}
            </Labelled>
            {tick("not_admitted", t("No tax for admitted patients. Use this for medicines: for them it is part of the treatment."))}
          </>
        )}
        {tick("same_total", t("The patient pays the same as now, with the tax inside. Use this for a printed MRP."))}
        <Labelled
          text={t("HSN or SAC code (optional)")}
          hint={t("4 to 8 digits. Empty: each item keeps the code it has.")}
        >
          {(id) => (
            <Input
              id={id}
              inputMode="numeric"
              maxLength={8}
              value={draft.code}
              onChange={(event) => set({ code: event.target.value })}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button variant="outline" onClick={() => onClose(false)}>
            {t("Go back")}
          </Button>
          <Button
            disabled={save.isPending || (taxed && !config.gstin)}
            onClick={() =>
              save.mutate({
                ...draft,
                ids,
                rate: taxed ? draft.rate : 0,
                not_admitted: taxed && draft.not_admitted,
                code: draft.code || null,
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

