import { useState } from "react";
import { toast } from "sonner";

import { Choice, ErrorState, Labelled, Loading, Section } from "@/components/Common";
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
import { shiftsPath } from "@/lib/api";
import { COLORS, colorOf, span } from "@/lib/roster";
import { useApi, useShifts, useT, useWrite } from "@/lib/shifts";
import { cn } from "@/lib/utils";
import type { ShiftType, Week } from "@/types";

type Draft = Omit<ShiftType, "id"> & { id?: string };
const NEW: Draft = { name: "", start_time: "07:00", end_time: "14:00", color: "blue" };

export function Setup() {
  const t = useT();
  const { facilityId, config } = useShifts();
  const [editing, setEditing] = useState<Draft | null>(null);
  const week = useApi<Week>(shiftsPath(facilityId, `week/?start=${config.today}`));
  const need = useWrite(
    (body: { location: string; shift: string; minimum: number }) => ({
      path: "needs/",
      body,
    }),
    () => toast.success(t("Saved")),
  );
  if (week.error)
    return <ErrorState error={week.error} retry={() => void week.refetch()} />;
  if (!week.data) return <Loading />;
  const { types, places, needs = [] } = week.data;
  return (
    <>
      <Section
        title={t("Shift times")}
        actions={
          <Button size="sm" onClick={() => setEditing(NEW)}>
            {t("Add a shift")}
          </Button>
        }
      >
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(14rem,1fr))] gap-3">
          {types.map((type) => (
            <li
              key={type.id}
              className={cn("flex items-center justify-between gap-2 rounded-lg border p-3 text-sm", colorOf(type.color))}
            >
              <span>
                <b className="block">{type.name}</b>
                {span(type)}
              </span>
              <Button size="sm" variant="outline" onClick={() => setEditing(type)}>
                {t("Change")}
              </Button>
            </li>
          ))}
        </ul>
      </Section>
      {types.length > 0 && (
        <Section title={t("Fewest people in each ward")}>
          <p className="text-sm text-muted-foreground">
            {t("The roster shows red when a shift has fewer people than this. All jobs count together. Empty means no check.")}
          </p>
          <div className="overflow-x-auto rounded-lg border bg-card">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b">
                  <th scope="col" className="p-2 text-left font-medium">
                    {t("Ward")}
                  </th>
                  {types.map((type) => (
                    <th key={type.id} scope="col" className="p-2 text-left font-medium">
                      {type.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {places.map((ward) => (
                  <tr key={ward.id} className="border-b last:border-b-0">
                    <th scope="row" className="p-2 text-left font-medium">
                      {ward.name}
                    </th>
                    {types.map((type) => {
                      const saved =
                        needs.find((n) => n.location === ward.id && n.shift === type.id)
                          ?.minimum ?? 0;
                      return (
                        <td key={type.id} className="p-2">
                          <Input
                            key={saved}
                            type="number"
                            min={0}
                            max={99}
                            className="w-20"
                            aria-label={`${ward.name}, ${type.name}`}
                            defaultValue={saved || ""}
                            onBlur={(event) => {
                              const minimum = Number(event.target.value);
                              if (minimum !== saved)
                                need.mutate({
                                  location: ward.id,
                                  shift: type.id,
                                  minimum,
                                });
                            }}
                          />
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}
      {editing && (
        <TypeDialog
          key={editing.id ?? "new"}
          type={editing}
          onClose={() => setEditing(null)}
        />
      )}
    </>
  );
}

function TypeDialog({ type, onClose }: { type: Draft; onClose: () => void }) {
  const t = useT();
  const [draft, setDraft] = useState(type);
  const done = () => {
    toast.success(t("Saved"));
    onClose();
  };
  const save = useWrite(
    ({ id, ...body }: Draft) => ({
      path: id ? `types/${id}/` : "types/",
      method: id ? "PUT" : "POST",
      body,
    }),
    done,
  );
  const remove = useWrite(
    (id: string) => ({ path: `types/${id}/`, method: "DELETE" }),
    done,
  );
  const set = (change: Partial<Draft>) => setDraft({ ...draft, ...change });
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{type.id ? t("Change shift") : t("Add a shift")}</DialogTitle>
          <DialogDescription>
            {t("Changes are for shifts given from now on. Shifts already on the roster stay as they are.")}
          </DialogDescription>
        </DialogHeader>
        <Labelled text={t("Name")}>
          {(id) => (
            <Input
              id={id}
              maxLength={40}
              value={draft.name}
              onChange={(event) => set({ name: event.target.value })}
            />
          )}
        </Labelled>
        <div className="grid grid-cols-2 gap-3">
          <Labelled text={t("Starts at")}>
            {(id) => (
              <Input
                id={id}
                type="time"
                value={draft.start_time}
                onChange={(event) => set({ start_time: event.target.value })}
              />
            )}
          </Labelled>
          <Labelled
            text={t("Ends at")}
            hint={
              draft.end_time && draft.end_time <= draft.start_time
                ? t("On the next day")
                : undefined
            }
          >
            {(id) => (
              <Input
                id={id}
                type="time"
                value={draft.end_time}
                onChange={(event) => set({ end_time: event.target.value })}
              />
            )}
          </Labelled>
        </div>
        <Labelled text={t("Colour")}>
          {(id) => (
            <Choice
              id={id}
              value={draft.color}
              onChange={(color) => set({ color })}
              options={Object.fromEntries(
                Object.entries(COLORS).map(([key, { name }]) => [key, t(name)]),
              )}
            />
          )}
        </Labelled>
        <DialogFooter>
          {type.id && (
            <Button
              variant="destructive"
              disabled={remove.isPending}
              onClick={() => remove.mutate(type.id!)}
            >
              {t("Stop using this shift")}
            </Button>
          )}
          <Button
            disabled={
              !draft.name.trim() ||
              !draft.start_time ||
              !draft.end_time ||
              save.isPending
            }
            onClick={() => save.mutate(draft)}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
