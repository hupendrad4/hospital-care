import { useDeferredValue, useState } from "react";
import { toast } from "sonner";

import { Choice, ErrorState, Labelled, Loading, Section } from "@/components/Common";
import { PaperNotes } from "@/components/PaperNotes";
import { ReasonDialog } from "@/components/ReasonDialog";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useAmbulance, useApi, useT, useWrite } from "@/lib/ambulance";
import { ambulancePath } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { example, money, PAPER, PAPERS, VEHICLE_KIND } from "@/lib/trips";
import type { CrewRow, Prices, Vehicle, VehicleKind } from "@/types";

export function Settings() {
  return (
    <>
      <Vehicles />
      <Crew />
      <PriceList />
    </>
  );
}

function useSaved(onClose: () => void) {
  const t = useT();
  return () => {
    toast.success(t("Saved"));
    onClose();
  };
}

function Vehicles() {
  const t = useT();
  const { facilityId, config } = useAmbulance();
  const [editing, setEditing] = useState<Vehicle | "new" | null>(null);
  const vehicles = useApi<{ results: Vehicle[] }>(ambulancePath(facilityId, "vehicles/"));
  return (
    <Section
      title={t("Vehicles")}
      actions={
        <Button size="sm" onClick={() => setEditing("new")}>
          {t("Add a vehicle")}
        </Button>
      }
    >
      <p className="text-sm text-muted-foreground">
        {t("You get a warning {{days}} days before a certificate or service runs out.", {
          days: config.warn_days,
        })}
      </p>
      {vehicles.error ? (
        <ErrorState error={vehicles.error} retry={() => void vehicles.refetch()} />
      ) : !vehicles.data ? (
        <Loading />
      ) : !vehicles.data.results.length ? (
        <p className="rounded-md border p-4 text-sm text-muted-foreground">
          {t("No vehicles yet.")}
        </p>
      ) : (
        <ul className="divide-y rounded-md border text-sm">
          {vehicles.data.results.map((vehicle) => (
            <li
              key={vehicle.id}
              className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
            >
              <div>
                <p className="font-medium">
                  {vehicle.registration} · {t(VEHICLE_KIND[vehicle.kind])}
                </p>
                <PaperNotes papers={vehicle.papers} />
              </div>
              <Button size="sm" variant="outline" onClick={() => setEditing(vehicle)}>
                {t("Change")}
              </Button>
            </li>
          ))}
        </ul>
      )}
      {editing && (
        <VehicleForm
          vehicle={editing === "new" ? undefined : editing}
          onClose={() => setEditing(null)}
        />
      )}
    </Section>
  );
}

function VehicleForm({
  vehicle,
  onClose,
}: {
  vehicle?: Vehicle;
  onClose: () => void;
}) {
  const t = useT();
  const [draft, setDraft] = useState({
    registration: vehicle?.registration ?? "",
    kind: vehicle?.kind ?? ("" as VehicleKind | ""),
    odometer: String(vehicle?.odometer ?? ""),
    equipment: vehicle?.equipment.join("\n") ?? "",
    insurance_until: vehicle?.insurance_until ?? "",
    fitness_until: vehicle?.fitness_until ?? "",
    pollution_until: vehicle?.pollution_until ?? "",
    service_due: vehicle?.service_due ?? "",
  });
  const set = (change: Partial<typeof draft>) => setDraft({ ...draft, ...change });
  const path = vehicle ? `vehicles/${vehicle.id}/` : "vehicles/";
  const done = useSaved(onClose);
  const save = useWrite(
    () => ({
      path,
      method: vehicle ? "PUT" : "POST",
      body: {
        registration: draft.registration,
        kind: draft.kind,
        odometer: Number(draft.odometer),
        equipment: draft.equipment.split("\n").filter((item) => item.trim()),
        ...Object.fromEntries(PAPERS.map((paper) => [paper, draft[paper] || null])),
      },
    }),
    done,
  );
  const remove = useWrite(() => ({ path, method: "DELETE" }), done);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{vehicle ? t("Change vehicle") : t("Add a vehicle")}</DialogTitle>
        </DialogHeader>
        <Labelled text={t("Registration number")}>
          {(id) => (
            <Input
              id={id}
              maxLength={20}
              value={draft.registration}
              onChange={(event) => set({ registration: event.target.value })}
            />
          )}
        </Labelled>
        <Labelled text={t("Kind of vehicle")}>
          {(id) => (
            <Choice
              id={id}
              value={draft.kind}
              onChange={(kind) => set({ kind: kind as VehicleKind })}
              options={Object.fromEntries(
                Object.entries(VEHICLE_KIND).map(([key, text]) => [key, t(text)]),
              )}
            />
          )}
        </Labelled>
        <Labelled text={t("Odometer reading (km)")}>
          {(id) => (
            <Input
              id={id}
              type="number"
              min={0}
              value={draft.odometer}
              onChange={(event) => set({ odometer: event.target.value })}
            />
          )}
        </Labelled>
        <div className="grid grid-cols-[repeat(auto-fit,minmax(11rem,1fr))] gap-3">
          {PAPERS.map((paper) => (
            <Labelled
              key={paper}
              text={
                paper === "service_due"
                  ? t("Next service by")
                  : t("{{paper}} valid until", { paper: t(PAPER[paper]) })
              }
            >
              {(id) => (
                <Input
                  id={id}
                  type="date"
                  value={draft[paper]}
                  onChange={(event) => set({ [paper]: event.target.value })}
                />
              )}
            </Labelled>
          ))}
        </div>
        <Labelled
          text={t("Equipment that must be in it")}
          hint={t("One item on each line. The crew tick these off when they check.")}
        >
          {(id) => (
            <Textarea
              id={id}
              rows={6}
              value={draft.equipment}
              onChange={(event) => set({ equipment: event.target.value })}
            />
          )}
        </Labelled>
        <DialogFooter>
          {vehicle && (
            <ReasonDialog
              action={t("Remove vehicle")}
              destructive
              reasonless
              pending={remove.isPending}
              onConfirm={() => remove.mutate(undefined)}
            >
              <p className="text-sm">
                {t("It is no longer offered for trips. Its old trips stay in the history.")}
              </p>
            </ReasonDialog>
          )}
          <Button
            disabled={
              !draft.registration.trim() ||
              !draft.kind ||
              draft.odometer === "" ||
              save.isPending
            }
            onClick={() => save.mutate(undefined)}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Crew() {
  const t = useT();
  const { facilityId } = useAmbulance();
  const [editing, setEditing] = useState<CrewRow | null>(null);
  const [adding, setAdding] = useState("");
  const crew = useApi<{ staff: CrewRow[] }>(ambulancePath(facilityId, "crew/"));
  const staff = crew.data?.staff ?? [];
  const licence = (row: CrewRow) =>
    !row.may_drive
      ? t("Helper only")
      : row.licence === "expired"
        ? t("Driving licence ran out on {{day}}. Cannot drive.", {
            day: formatDate(row.licence_until!),
          })
        : row.licence === "soon"
          ? t("May drive. Licence runs out soon, on {{day}}.", {
              day: formatDate(row.licence_until!),
            })
          : t("May drive. Licence until {{day}}.", {
              day: formatDate(row.licence_until!),
            });
  return (
    <Section title={t("Crew")}>
      {crew.error ? (
        <ErrorState error={crew.error} retry={() => void crew.refetch()} />
      ) : !crew.data ? (
        <Loading />
      ) : (
        <>
          <ul className="divide-y rounded-md border text-sm">
            {staff
              .filter((row) => row.crew)
              .map((row) => (
                <li
                  key={row.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
                >
                  <div>
                    <p className="font-medium">{row.name}</p>
                    <p
                      className={
                        row.licence === "expired"
                          ? "font-semibold text-red-700 dark:text-red-300"
                          : "text-muted-foreground"
                      }
                    >
                      {licence(row)}
                    </p>
                  </div>
                  <Button size="sm" variant="outline" onClick={() => setEditing(row)}>
                    {t("Change")}
                  </Button>
                </li>
              ))}
            {!staff.some((row) => row.crew) && (
              <li className="p-4 text-muted-foreground">{t("No crew yet.")}</li>
            )}
          </ul>
          <div className="flex flex-wrap items-end gap-2">
            <div className="max-w-80 min-w-48 grow">
              <Labelled text={t("Add someone from the hospital's staff")}>
                {(id) => (
                  <Choice
                    id={id}
                    value={adding}
                    onChange={setAdding}
                    options={Object.fromEntries(
                      staff
                        .filter((row) => !row.crew)
                        .map((row) => [row.id, `${row.name} (${row.jobs.join(", ")})`]),
                    )}
                  />
                )}
              </Labelled>
            </div>
            <Button
              variant="outline"
              disabled={!adding}
              onClick={() => setEditing(staff.find((row) => row.id === adding) ?? null)}
            >
              {t("Add to crew")}
            </Button>
          </div>
        </>
      )}
      {editing && (
        <CrewForm
          row={editing}
          onClose={() => {
            setEditing(null);
            setAdding("");
          }}
        />
      )}
    </Section>
  );
}

function CrewForm({ row, onClose }: { row: CrewRow; onClose: () => void }) {
  const t = useT();
  const [drives, setDrives] = useState(row.may_drive);
  const [until, setUntil] = useState(row.licence_until ?? "");
  const done = useSaved(onClose);
  const save = useWrite(
    () => ({
      path: "crew/",
      body: {
        user: row.id,
        may_drive: drives,
        licence_until: drives ? until : null,
      },
    }),
    done,
  );
  const remove = useWrite(() => ({ path: `crew/${row.id}/`, method: "DELETE" }), done);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{row.name}</DialogTitle>
        </DialogHeader>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-primary-700"
            checked={drives}
            onChange={(event) => setDrives(event.target.checked)}
          />
          {t("May drive an ambulance")}
        </label>
        {drives && (
          <Labelled
            text={t("Driving licence valid until")}
            hint={t("Look at the licence itself. Do not upload a copy of it.")}
          >
            {(id) => (
              <Input
                id={id}
                type="date"
                value={until}
                onChange={(event) => setUntil(event.target.value)}
              />
            )}
          </Labelled>
        )}
        <DialogFooter>
          {row.crew && (
            <ReasonDialog
              action={t("Remove from crew")}
              destructive
              reasonless
              pending={remove.isPending}
              onConfirm={() => remove.mutate(undefined)}
            />
          )}
          <Button
            disabled={(drives && !until) || save.isPending}
            onClick={() => save.mutate(undefined)}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function PriceList() {
  const t = useT();
  const { facilityId } = useAmbulance();
  const [editing, setEditing] = useState<Prices["prices"][number] | null>(null);
  const prices = useApi<Prices>(ambulancePath(facilityId, "prices/"));
  return (
    <Section title={t("Prices")}>
      <p className="text-sm text-muted-foreground">
        {t("A new price is used for trips that finish from now on.")}
      </p>
      {prices.error ? (
        <ErrorState error={prices.error} retry={() => void prices.refetch()} />
      ) : !prices.data ? (
        <Loading />
      ) : (
        <ul className="divide-y rounded-md border text-sm">
          {prices.data.prices.map((price) => (
            <li
              key={price.kind}
              className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
            >
              <div>
                <p className="font-medium">{t(VEHICLE_KIND[price.kind])}</p>
                <p className="text-muted-foreground">
                  {!price.item
                    ? t("No price set")
                    : !price.item.active || price.item.price === null
                      ? t("The price list item can no longer be used. Choose another.")
                      : t("{{base}} for up to {{km}} km, then {{per}} a km", {
                          base: money(price.item.price),
                          km: price.included_km,
                          per: money(price.per_km),
                        })}
                  {price.item?.taxed && ` ${t("plus tax")}`}
                </p>
              </div>
              <Button size="sm" variant="outline" onClick={() => setEditing(price)}>
                {t("Change")}
              </Button>
            </li>
          ))}
        </ul>
      )}
      {editing && <PriceForm price={editing} onClose={() => setEditing(null)} />}
    </Section>
  );
}

function PriceForm({
  price,
  onClose,
}: {
  price: Prices["prices"][number];
  onClose: () => void;
}) {
  const t = useT();
  const { facilityId } = useAmbulance();
  const [item, setItem] = useState(price.item);
  const [included, setIncluded] = useState(String(price.included_km));
  const [perKm, setPerKm] = useState(String(Number(price.per_km)));
  const [text, setText] = useState("");
  const search = useDeferredValue(text.trim());
  const found = useApi<Prices>(
    ambulancePath(facilityId, `prices/?${new URLSearchParams({ search })}`),
  );
  const save = useWrite(
    (chosen: string | null) => ({
      path: "prices/",
      body: chosen
        ? {
            kind: price.kind,
            charge_definition: chosen,
            included_km: Number(included),
            per_km: perKm,
          }
        : { kind: price.kind },
    }),
    useSaved(onClose),
  );
  const km = Number(included) + 5;
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {t("Price: {{kind}}", { kind: t(VEHICLE_KIND[price.kind]) })}
          </DialogTitle>
        </DialogHeader>
        <Labelled
          text={t("Base price, from the hospital's price list")}
          hint={t("Not there? Add it first in Settings, Rate list. Amounts are changed there too.")}
        >
          {(id) => (
            <Input
              id={id}
              type="search"
              placeholder={t("Search the price list")}
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
          )}
        </Labelled>
        {found.error ? (
          <ErrorState error={found.error} />
        ) : !found.data ? (
          <Loading />
        ) : (
          <div
            role="radiogroup"
            aria-label={t("Price list")}
            className="max-h-48 divide-y overflow-y-auto rounded-md border text-sm"
          >
            {[
              ...(item && !found.data.items.some((row) => row.id === item.id)
                ? [item]
                : []),
              ...found.data.items,
            ].map((row) => (
              <label
                key={row.id}
                className="flex cursor-pointer items-center gap-3 px-3 py-2 hover:bg-muted-background has-checked:bg-muted"
              >
                <input
                  type="radio"
                  name="ambulance-price"
                  disabled={row.price === null}
                  checked={item?.id === row.id}
                  onChange={() => setItem(row)}
                />
                <span className="grow">{row.title}</span>
                <span>
                  {row.price === null ? t("No price set") : money(row.price)}
                  {row.taxed && ` ${t("plus tax")}`}
                </span>
              </label>
            ))}
          </div>
        )}
        <div className="grid grid-cols-[repeat(auto-fit,minmax(11rem,1fr))] gap-3">
          <Labelled text={t("Kilometres included")}>
            {(id) => (
              <Input
                id={id}
                type="number"
                min={0}
                value={included}
                onChange={(event) => setIncluded(event.target.value)}
              />
            )}
          </Labelled>
          <Labelled text={t("Price for each km after that (₹)")}>
            {(id) => (
              <Input
                id={id}
                type="number"
                min={0}
                step="0.01"
                value={perKm}
                onChange={(event) => setPerKm(event.target.value)}
              />
            )}
          </Labelled>
        </div>
        {item?.price && (
          <p className="text-sm">
            {t("Example: {{km}} km costs {{amount}}", {
              km,
              amount: money(example(item.price, Number(included), perKm, km)),
            })}
            {item.taxed && ` ${t("plus tax")}`}
          </p>
        )}
        <DialogFooter>
          {price.item && (
            <ReasonDialog
              action={t("Remove price")}
              destructive
              reasonless
              pending={save.isPending}
              onConfirm={() => save.mutate(null)}
            />
          )}
          <Button
            disabled={!item || included === "" || perKm === "" || save.isPending}
            onClick={() => save.mutate(item!.id)}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
