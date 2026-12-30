import { useState } from "react";
import { toast } from "sonner";

import { Choice, ErrorState, Labelled, Loading, Section } from "@/components/Common";
import { LeaveNote, Left } from "@/components/Mine";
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
import { KINDS } from "@/lib/pay";
import { useApi, usePayroll, useT, useWrite } from "@/lib/payroll";
import type { Balances as Data, Person } from "@/types";

/** Only for people who decide leave: it shows what kind of leave each person took. */
export function Balances() {
  const t = useT();
  const { facilityId, config } = usePayroll();
  const [year, setYear] = useState(Number(config.today.slice(0, 4)));
  // Null is the hospital's own setting.
  const [editing, setEditing] = useState<{ user: Person | null } | null>(null);
  const list = useApi<Data>(payrollPath(facilityId, `balances/?year=${year}`));
  const kinds = Object.keys(KINDS);
  return (
    <Section
      title={t("Leave left in {{year}}", { year })}
      actions={
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => setYear(year - 1)}>
            {year - 1}
          </Button>
          <Button variant="outline" size="sm" onClick={() => setYear(year + 1)}>
            {year + 1}
          </Button>
          <Button size="sm" onClick={() => setEditing({ user: null })}>
            {t("Days for everyone")}
          </Button>
        </div>
      }
    >
      <LeaveNote />
      {list.error ? (
        <ErrorState error={list.error} retry={() => void list.refetch()} />
      ) : !list.data ? (
        <Loading />
      ) : (
        <div className="overflow-x-auto rounded-lg border bg-card">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b">
                <th scope="col" className="p-2 text-left font-medium">
                  {t("Name")}
                </th>
                {kinds.map((kind) => (
                  <th key={kind} scope="col" className="p-2 text-left font-medium">
                    {t(KINDS[kind])}
                  </th>
                ))}
                <th scope="col" className="p-2 text-left font-medium">
                  {t("Change")}
                </th>
              </tr>
              <tr className="border-b text-muted-foreground">
                <th scope="row" className="p-2 text-left font-medium">
                  {t("Days for everyone")}
                </th>
                {kinds.map((kind) => (
                  <td key={kind} className="p-2">
                    {list.data.defaults[kind] ?? "–"}
                  </td>
                ))}
                <td />
              </tr>
            </thead>
            <tbody>
              {list.data.people.map(({ user, leave }) => (
                <tr key={user.id} className="border-b last:border-b-0">
                  <th scope="row" className="p-2 text-left font-medium">
                    {user.name}
                  </th>
                  {kinds.map((kind) => {
                    const row = leave.find((item) => item.kind === kind)!;
                    return (
                      <td key={kind} className="p-2">
                        {row.days === null ? (
                          t("Used {{used}}", { used: row.used })
                        ) : (
                          <>
                            <Left row={row} />{" "}
                            <span className="text-muted-foreground">
                              {t("of {{days}}", { days: row.days })}
                              {row.own && ` (${t("own")})`}
                            </span>
                          </>
                        )}
                      </td>
                    );
                  })}
                  <td className="p-2">
                    {user.id !== config.user && (
                      <Button
                        size="sm"
                        variant="outline"
                        aria-label={`${t("Change")}: ${user.name}`}
                        onClick={() => setEditing({ user })}
                      >
                        {t("Change")}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {editing && (
        <AllowanceDialog
          user={editing.user}
          year={year}
          onClose={() => setEditing(null)}
        />
      )}
    </Section>
  );
}

function AllowanceDialog({
  user,
  year,
  onClose,
}: {
  user: Person | null;
  year: number;
  onClose: () => void;
}) {
  const t = useT();
  const [kind, setKind] = useState("casual");
  const [days, setDays] = useState("");
  const save = useWrite(
    (value: number | null) => ({
      path: "balances/",
      body: { user: user?.id ?? null, kind, year, days: value },
    }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {user
              ? t("Leave days for {{name}}", { name: user.name })
              : t("Leave days for everyone")}
          </DialogTitle>
          <DialogDescription>
            {t("From {{year}} on, until you set another number for a later year.", {
              year,
            })}
          </DialogDescription>
        </DialogHeader>
        <Labelled text={t("Type of leave")}>
          {(id) => (
            <Choice
              id={id}
              value={kind}
              onChange={setKind}
              options={Object.fromEntries(
                Object.entries(KINDS)
                  .filter(([key]) => key !== "unpaid")
                  .map(([key, name]) => [key, t(name)]),
              )}
            />
          )}
        </Labelled>
        <Labelled text={t("Days a year")}>
          {(id) => (
            <Input
              id={id}
              type="number"
              inputMode="numeric"
              min={0}
              max={366}
              value={days}
              onChange={(event) => setDays(event.target.value)}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button
            variant="outline"
            disabled={save.isPending}
            onClick={() => save.mutate(null)}
          >
            {user ? t("Same as everyone") : t("No number")}
          </Button>
          <Button
            disabled={days === "" || save.isPending}
            onClick={() => save.mutate(Number(days))}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
