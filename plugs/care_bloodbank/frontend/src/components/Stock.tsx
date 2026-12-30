import { useDeferredValue, useState } from "react";

import { Choice, ErrorState, Loading, Section } from "@/components/Common";
import { Nothing, Warnings } from "@/components/Form";
import { ReceiveDialog } from "@/components/ReceiveDialog";
import { UnitList } from "@/components/UnitList";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { bloodbankPath } from "@/lib/api";
import { COMPONENTS, countOf, GROUPS, showGroup, STATUS } from "@/lib/blood";
import { useApi, useBloodbank, useT } from "@/lib/bloodbank";
import { formatDateTime } from "@/lib/format";
import type { Stock as StockData, Unit } from "@/types";

export function Stock() {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const [receiving, setReceiving] = useState(false);
  const [filter, setFilter] = useState({ status: "", component: "", group: "" });
  const stock = useApi<StockData>(bloodbankPath(facilityId, "stock/"), {
    refetchInterval: 60_000,
  });
  if (stock.error)
    return <ErrorState error={stock.error} retry={() => void stock.refetch()} />;
  if (!stock.data) return <Loading />;
  const { free, kept, low, expiring, expired, waiting, reactive = 0, now, expiring_days } = stock.data;
  const show = (change: Partial<typeof filter>) =>
    setFilter({ status: "", component: "", group: "", ...change });
  return (
    <>
      <Warnings
        title={t("Too few bags")}
        items={low.map((row) =>
          t("{{kind}}, group {{group}}: {{count}} left, the hospital wants at least {{least}}", {
            kind: t(COMPONENTS[row.component]),
            group: showGroup(row.group),
            count: row.count,
            least: row.least,
          }),
        )}
      />
      <Section
        title={t("Bags ready to use")}
        actions={
          config.permissions.manage && (
            <Button onClick={() => setReceiving(true)}>{t("Add bags")}</Button>
          )
        }
      >
        <div className="overflow-x-auto rounded-lg border bg-card">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b">
                <th scope="col" className="p-2 text-left font-medium">
                  {t("Kind")}
                </th>
                {GROUPS.map((group) => (
                  <th key={group} scope="col" className="p-2 text-center font-semibold whitespace-nowrap">
                    {showGroup(group)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(COMPONENTS).map(([component, name]) => (
                <tr key={component} className="border-b last:border-b-0">
                  <th scope="row" className="p-2 text-left font-medium whitespace-nowrap">
                    {t(name)}
                  </th>
                  {GROUPS.map((group) => {
                    const count = countOf(free, component, group);
                    const held = countOf(kept, component, group);
                    const short = low.some(
                      (row) => row.component === component && row.group === group,
                    );
                    return (
                      <td key={group} className="p-1 text-center">
                        <button
                          type="button"
                          onClick={() => show({ status: "available", component, group })}
                          aria-label={t("{{kind}} {{group}}: {{count}} ready", {
                            kind: t(name),
                            group: showGroup(group),
                            count,
                          })}
                          className="min-w-14 cursor-pointer rounded-md p-1.5 tabular-nums outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring"
                        >
                          <span className={count ? "text-lg font-bold" : "text-muted-foreground"}>
                            {count}
                          </span>
                          {held > 0 && (
                            <span className="block text-xs text-muted-foreground">
                              {t("+{{count}} kept", { count: held })}
                            </span>
                          )}
                          {short && (
                            <span className="block text-xs font-semibold text-red-700 dark:text-red-300">
                              {t("Low")}
                            </span>
                          )}
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-sm text-muted-foreground">
          {t("Counted at {{time}}. Expired and untested bags are not counted. Press a number to see the bags.", {
            time: formatDateTime(now),
          })}
        </p>
        <div className="flex flex-wrap gap-2">
          {reactive > 0 && (
            <Button variant="destructive-solid" size="sm" onClick={() => show({ status: "reactive" })}>
              {t("Reactive, discard now: {{count}}", { count: reactive })}
            </Button>
          )}
          {waiting > 0 && (
            <Button variant="outline" size="sm" onClick={() => show({ status: "quarantine" })}>
              {t("Waiting for tests or a second person: {{count}}", { count: waiting })}
            </Button>
          )}
          {expired > 0 && (
            <Button variant="outline" size="sm" onClick={() => show({ status: "expired" })}>
              {t("Expired, to discard: {{count}}", { count: expired })}
            </Button>
          )}
        </div>
      </Section>
      {expiring.length > 0 && (
        <Section
          title={t("Expiring soon")}
          actions={<Badge variant="warning">{expiring.length}</Badge>}
        >
          <p className="text-sm text-muted-foreground">
            {t("Within {{count}} days. Use these first.", { count: expiring_days })}
          </p>
          <UnitList units={expiring} />
        </Section>
      )}
      <Bags key={JSON.stringify(filter)} start={filter} />
      {receiving && <ReceiveDialog onClose={() => setReceiving(false)} />}
    </>
  );
}

function Bags({ start }: { start: { status: string; component: string; group: string } }) {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const bank = config.permissions.manage || config.permissions.confirm;
  const [filter, setFilter] = useState(start);
  const [text, setText] = useState("");
  const search = useDeferredValue(text.trim());
  const units = useApi<{ results: Unit[]; more: boolean }>(
    bloodbankPath(facilityId, `units/?${new URLSearchParams({ ...filter, search })}`),
  );
  const set = (name: keyof typeof filter) => (value: string) =>
    setFilter({ ...filter, [name]: value });
  return (
    <Section title={t("Find a bag")}>
      <div className="flex flex-wrap items-center gap-2">
        <Input
          type="search"
          className="max-w-72 min-w-48 grow"
          aria-label={t("Bag number")}
          placeholder={t("Type or scan a bag number")}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <div className="max-w-56 min-w-40 grow">
          <Choice
            label={t("Where it is")}
            value={filter.status}
            onChange={set("status")}
            none={t("All in stock")}
            options={{
              ...Object.fromEntries(
                Object.entries(STATUS).map(([key, { name }]) => [key, t(name)]),
              ),
              expired: t("Expired"),
              ...(bank && { reactive: t("Reactive, to discard") }),
            }}
          />
        </div>
        <div className="max-w-56 min-w-40 grow">
          <Choice
            label={t("Kind")}
            value={filter.component}
            onChange={set("component")}
            none={t("Every kind")}
            options={Object.fromEntries(
              Object.entries(COMPONENTS).map(([key, name]) => [key, t(name)]),
            )}
          />
        </div>
        <div className="max-w-40 min-w-32 grow">
          <Choice
            label={t("Group")}
            value={filter.group}
            onChange={set("group")}
            none={t("Every group")}
            options={Object.fromEntries(GROUPS.map((group) => [group, showGroup(group)]))}
          />
        </div>
      </div>
      {units.error ? (
        <ErrorState error={units.error} retry={() => void units.refetch()} />
      ) : !units.data ? (
        <Loading />
      ) : units.data.results.length ? (
        <>
          <UnitList units={units.data.results} />
          {units.data.more && (
            <p className="text-sm text-muted-foreground">
              {t("Only the first 200 are shown. Search to find others.")}
            </p>
          )}
        </>
      ) : (
        <Nothing>{t("No bags found.")}</Nothing>
      )}
    </Section>
  );
}
