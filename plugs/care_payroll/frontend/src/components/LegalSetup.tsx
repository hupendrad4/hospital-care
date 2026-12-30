import { useState } from "react";
import { toast } from "sonner";

import { Choice, ErrorState, Labelled, Loading, Section, Tick } from "@/components/Common";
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
import { payrollPath } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";
import { ITEMS, money, monthName } from "@/lib/pay";
import { useApi, usePayroll, useT, useWrite } from "@/lib/payroll";
import type { Item, Legal, LegalSettings, Rate, Slab } from "@/types";

const ITEM_KEYS = Object.keys(ITEMS) as Item[];

/** PF, ESI, professional tax and income tax: on or off, and their rates. */
export function LegalSetup() {
  const t = useT();
  const { facilityId, config } = usePayroll();
  const can = config.permissions.manage;
  const [open, setOpen] = useState(false);
  const [rate, setRate] = useState<Rate | null>(null);
  const list = useApi<Legal>(payrollPath(facilityId, "legal/"));
  if (list.error)
    return <ErrorState error={list.error} retry={() => void list.refetch()} />;
  if (!list.data) return <Loading />;
  const { settings, states, similar, rates } = list.data;
  const now = (kind: Item) => rates.find((row) => row.kind === kind && row.now);
  return (
    <Section
      title={t("PF, ESI and tax")}
      actions={
        can && (
          <Button size="sm" onClick={() => setOpen(true)}>
            {t("Change")}
          </Button>
        )
      }
    >
      <p className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100">
        {t("Turn these on and the payslip works them out. Ask your accountant to check the rates below and the first month before you pay.")}
      </p>
      {!list.data.tax_checked && settings.tds && (
        <p className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-950 dark:border-red-700 dark:bg-red-950 dark:text-red-100">
          {t("The income tax rules in this program are from an earlier tax year. Ask your accountant for each person's amount and enter it under Tax.")}
        </p>
      )}
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,18rem),1fr))] gap-3">
        {ITEM_KEYS.map((item) => {
          const row = now(item);
          return (
            <li key={item} className="flex flex-col gap-1 rounded-lg border bg-card p-3 text-sm">
              <span className="flex items-center justify-between gap-2">
                <b className="font-semibold">{t(ITEMS[item])}</b>
                <Badge variant={settings[item] ? "green" : "secondary"}>
                  {settings[item]
                    ? t("On since {{month}}", { month: monthName(settings[item]) })
                    : t("Off")}
                </Badge>
              </span>
              <RateText item={item} rate={row} state={states[settings.state]} />
              {settings[item] && similar[item] && (
                <span className="text-red-700 dark:text-red-300">
                  {t("Your own lines may take this a second time: {{names}}", {
                    names: similar[item].join(", "),
                  })}
                </span>
              )}
              {can && item !== "tds" && (
                <Button
                  size="sm"
                  variant="outline"
                  className="mt-auto self-start"
                  aria-label={`${t("Change rates")}: ${t(ITEMS[item])}`}
                  onClick={() =>
                    setRate(
                      row ?? {
                        kind: item,
                        start: config.today,
                        id: null,
                        now: false,
                        data: { slabs: [], special_month: null },
                      },
                    )
                  }
                >
                  {t("Change rates")}
                </Button>
              )}
            </li>
          );
        })}
      </ul>
      {open && (
        <SettingsDialog legal={list.data} onClose={() => setOpen(false)} />
      )}
      {rate && (
        <RateDialog
          rate={rate}
          own={rates.filter((row) => row.kind === rate.kind && row.id)}
          onClose={() => setRate(null)}
        />
      )}
    </Section>
  );
}

function RateText({ item, rate, state }: { item: Item; rate?: Rate; state?: string }) {
  const t = useT();
  if (item === "tds")
    return (
      <span>
        {t("Each month takes an equal part of the tax for the year. New tax rules, unless a person chose the old ones.")}
      </span>
    );
  if (!rate) return <span>{t("Choose your state, or enter the amounts.")}</span>;
  const { data } = rate;
  if (item === "pt")
    return (
      <span>
        {rate.id ? t("Your own amounts") : state}, {t("since {{date}}", { date: formatDate(rate.start) })}
      </span>
    );
  return (
    <span>
      {t("Person {{own}}%, hospital {{hospital}}%, up to {{limit}} a month", {
        own: data.employee,
        hospital: data.employer,
        limit: money(String(data.ceiling)),
      })}
      {", "}
      {t("since {{date}}", { date: formatDate(rate.start) })}
    </span>
  );
}

function SettingsDialog({ legal, onClose }: { legal: Legal; onClose: () => void }) {
  const t = useT();
  const { config } = usePayroll();
  const [draft, setDraft] = useState<LegalSettings>(legal.settings);
  const [checked, setChecked] = useState(false);
  const save = useWrite(
    (body: object) => ({ path: "legal/", body }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  const set = (change: Partial<LegalSettings>) => setDraft({ ...draft, ...change });
  const twice = ITEM_KEYS.filter((item) => draft[item] && !legal.settings[item]).flatMap(
    (item) => legal.similar[item] ?? [],
  );
  const numbers = {
    pf_code: t("PF code of the hospital"),
    esi_code: t("ESI code of the hospital"),
    pt_number: t("Professional tax number"),
    tan: t("TAN (for income tax)"),
  };
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("PF, ESI and tax")}</DialogTitle>
          <DialogDescription>
            {t("Changes every month that is not final yet.")}
          </DialogDescription>
        </DialogHeader>
        <div className="flex max-h-[60vh] flex-col gap-4 overflow-y-auto p-1">
          {ITEM_KEYS.map((item) => (
            <div key={item} className="flex flex-col gap-2 rounded-lg border p-3">
              <Tick
                text={t(ITEMS[item])}
                checked={!!draft[item]}
                onChange={(on) => set({ [item]: on ? config.today.slice(0, 7) : "" })}
              />
              {draft[item] && (
                <Labelled text={t("From which month")}>
                  {(id) => (
                    <Input
                      id={id}
                      type="month"
                      value={draft[item]}
                      onChange={(event) =>
                        event.target.value && set({ [item]: event.target.value })
                      }
                    />
                  )}
                </Labelled>
              )}
              {item === "pt" && draft.pt && (
                <Labelled text={t("State")}>
                  {(id) => (
                    <Choice
                      id={id}
                      value={draft.state}
                      onChange={(state) => set({ state })}
                      options={legal.states}
                      none={t("Another state: I enter the amounts")}
                    />
                  )}
                </Labelled>
              )}
            </div>
          ))}
          <Labelled
            text={t("Basic pay, percent of the salary")}
            hint={t("PF and ESI are taken from basic pay. By law at least half of all pay counts, also when this is lower.")}
          >
            {(id) => (
              <Input
                id={id}
                type="number"
                min={1}
                max={100}
                value={draft.basic_percent}
                onChange={(event) => set({ basic_percent: event.target.value })}
              />
            )}
          </Labelled>
          <div className="grid gap-3 sm:grid-cols-2">
            {Object.entries(numbers).map(([key, name]) => (
              <Labelled key={key} text={name}>
                {(id) => (
                  <Input
                    id={id}
                    maxLength={key === "tan" ? 10 : 30}
                    value={draft[key as keyof typeof numbers]}
                    onChange={(event) =>
                      set({ [key]: event.target.value.toUpperCase().trim() })
                    }
                  />
                )}
              </Labelled>
            ))}
          </div>
          {twice.length > 0 && (
            <div className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-950 dark:border-red-700 dark:bg-red-950 dark:text-red-100">
              <p>
                {t("You already have your own lines for this: {{names}}. Stop using them, or the money is taken twice.", {
                  names: twice.join(", "),
                })}
              </p>
              <Tick
                text={t("I checked: these lines are for something else")}
                checked={checked}
                onChange={setChecked}
              />
            </div>
          )}
          {legal.changes.length > 0 && (
            <ul className="text-sm text-muted-foreground">
              {legal.changes.map((change) => (
                <li key={change.at}>
                  {t("Changed by {{name}}, {{date}}", {
                    name: change.by,
                    date: formatDateTime(change.at),
                  })}
                </li>
              ))}
            </ul>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={save.isPending || !draft.basic_percent || (twice.length > 0 && !checked)}
            onClick={() => save.mutate({ ...draft, lines_checked: checked })}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function RateDialog({
  rate,
  own,
  onClose,
}: {
  rate: Rate;
  own: Rate[];
  onClose: () => void;
}) {
  const t = useT();
  const { config } = usePayroll();
  const [start, setStart] = useState(`${config.today.slice(0, 7)}-01`);
  const [data, setData] = useState(rate.data);
  const done = () => {
    toast.success(t("Saved"));
    onClose();
  };
  const save = useWrite((body: object) => ({ path: "rates/", body }), done);
  const remove = useWrite(
    (id: string) => ({ path: `rates/${id}/`, method: "DELETE" }),
    done,
  );
  const names: Record<string, string> = {
    ceiling: t("Highest monthly wage that counts"),
    ceiling_disabled: t("The same for people with a disability"),
    employee: t("Taken from the person (%)"),
    employer: t("Paid by the hospital (%)"),
    pension: t("Of that, for the pension (%)"),
    insurance: t("Insurance, paid by the hospital (%)"),
    admin: t("Charges, paid by the hospital (%)"),
    admin_least: t("Lowest charges a month"),
    free_daily: t("Nothing is taken up to this daily wage"),
  };
  const slabs = data.slabs;
  const setSlab = (index: number, change: Partial<Slab>) =>
    setData({
      ...data,
      slabs: slabs!.map((row, i) => (i === index ? { ...row, ...change } : row)),
    });
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {t("Change rates")}: {t(ITEMS[rate.kind])}
          </DialogTitle>
          <DialogDescription>
            {t("Earlier months keep the rates they had. Ask your accountant for the new ones.")}
          </DialogDescription>
        </DialogHeader>
        <div className="flex max-h-[60vh] flex-col gap-4 overflow-y-auto p-1">
          <Labelled text={t("New rates from")}>
            {(id) => (
              <Input
                id={id}
                type="date"
                value={start}
                onChange={(event) => setStart(event.target.value)}
              />
            )}
          </Labelled>
          {slabs ? (
            <>
              {slabs.map((row, index) => (
                <fieldset key={index} className="grid grid-cols-2 gap-2 rounded-lg border p-3">
                  <legend className="px-1 text-sm">{t("Row {{number}}", { number: index + 1 })}</legend>
                  <Labelled text={t("For")}>
                    {(id) => (
                      <Choice
                        id={id}
                        value={row.who}
                        onChange={(who) => setSlab(index, { who })}
                        options={{ all: t("Everyone"), men: t("Men"), women: t("Women") }}
                      />
                    )}
                  </Labelled>
                  <Labelled text={t("Monthly pay up to")} hint={t("Empty: no limit")}>
                    {(id) => (
                      <Input
                        id={id}
                        type="number"
                        min={0}
                        value={row.up_to ?? ""}
                        onChange={(event) =>
                          setSlab(index, { up_to: event.target.value || null })
                        }
                      />
                    )}
                  </Labelled>
                  <Labelled text={t("Tax a month")}>
                    {(id) => (
                      <Input
                        id={id}
                        type="number"
                        min={0}
                        value={row.amount}
                        onChange={(event) =>
                          setSlab(index, {
                            amount: event.target.value,
                            ...(data.special_month ? {} : { special: event.target.value }),
                          })
                        }
                      />
                    )}
                  </Labelled>
                  {data.special_month ? (
                    <Labelled text={t("Tax in February")}>
                      {(id) => (
                        <Input
                          id={id}
                          type="number"
                          min={0}
                          value={row.special}
                          onChange={(event) => setSlab(index, { special: event.target.value })}
                        />
                      )}
                    </Labelled>
                  ) : null}
                  <Button
                    size="sm"
                    variant="outline"
                    className="self-end justify-self-start"
                    onClick={() =>
                      setData({ ...data, slabs: slabs.filter((_, i) => i !== index) })
                    }
                  >
                    {t("Remove")}
                  </Button>
                </fieldset>
              ))}
              <Button
                variant="outline"
                onClick={() =>
                  setData({
                    ...data,
                    slabs: [...slabs, { who: "all", up_to: null, amount: "0", special: "0" }],
                  })
                }
              >
                {t("Add a row")}
              </Button>
              <Tick
                text={t("February has another amount")}
                checked={!!data.special_month}
                onChange={(on) => setData({ ...data, special_month: on ? 2 : null })}
              />
            </>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {Object.entries(data).map(([key, value]) => (
                <Labelled key={key} text={names[key] ?? key}>
                  {(id) => (
                    <Input
                      id={id}
                      type="number"
                      min={0}
                      step="0.01"
                      value={String(value ?? "")}
                      onChange={(event) => setData({ ...data, [key]: event.target.value })}
                    />
                  )}
                </Labelled>
              ))}
            </div>
          )}
          {own.length > 0 && (
            <ul className="flex flex-col gap-2 text-sm">
              {own.map((row) => (
                <li key={row.id} className="flex items-center justify-between gap-2">
                  {t("Your own rates since {{date}}", { date: formatDate(row.start) })}
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(row.id!)}
                  >
                    {t("Remove")}
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={!start || save.isPending || slabs?.length === 0}
            onClick={() => save.mutate({ kind: rate.kind, start, data })}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
