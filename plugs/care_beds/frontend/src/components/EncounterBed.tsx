import { useState } from "react";

import { useGiveBed } from "@/components/BedDialog";
import { BedMap, todayDates } from "@/components/BedMap";
import { ErrorState, Loading, Section } from "@/components/Common";
import { WardWarning } from "@/components/WardWarning";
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
import { bedsPath } from "@/lib/api";
import { useApi, useBeds, useT } from "@/lib/beds";
import { categoryOf, money } from "@/lib/board";
import { formatDate, formatDateTime } from "@/lib/format";
import type { Bed, Category, Stay } from "@/types";

export interface EncounterInfo {
  id: string;
  status: string;
  facility: { id: string };
  patient: { id: string; name: string };
}
const IN_HOSPITAL = ["in_progress", "on_hold"];
const NOT_CHARGED = ["aborted", "entered_in_error", "not_billable"];

/** One patient's bed, earlier beds and daily charges. */
export function EncounterBed({ encounter }: { encounter: EncounterInfo }) {
  const t = useT();
  const { facilityId, config } = useBeds();
  const [choosing, setChoosing] = useState(false);
  const stay = useApi<Stay>(bedsPath(facilityId, `stays/${encounter.id}/`));
  if (stay.error)
    return <ErrorState error={stay.error} retry={() => void stay.refetch()} />;
  if (!stay.data) return <Loading />;
  const { stays, days } = stay.data;
  const current = stays.find((row) => row.active);
  const total = (days ?? [])
    .filter((day) => !NOT_CHARGED.includes(day.status))
    .reduce((sum, day) => sum + Number(day.amount), 0);
  return (
    <div className="@container flex flex-col gap-6">
      <Section
        title={t("Bed now")}
        actions={
          config.permissions.admit &&
          IN_HOSPITAL.includes(encounter.status) && (
            <Button onClick={() => setChoosing(true)}>
              {current ? t("Move to another bed") : t("Choose a bed")}
            </Button>
          )
        }
      >
        {current ? (
          <div className="rounded-lg border p-4">
            <p className="text-lg font-semibold">{current.bed}</p>
            <p className="text-sm text-muted-foreground">
              {[
                current.ward,
                current.category?.name,
                current.category?.price &&
                  `${money(current.category.price)} ${t("a day")}`,
                `${t("since")} ${formatDateTime(current.start)}`,
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">
            {t("This patient has no bed now.")}
          </p>
        )}
      </Section>
      {days && days.length > 0 && (
        <Section title={t("Bed charges")}>
          <ul className="divide-y rounded-md border text-sm">
            {days.map((day) => (
              <li
                key={day.date}
                className="flex flex-wrap justify-between gap-2 px-4 py-2"
              >
                <span>
                  {formatDate(`${day.date}T00:00`)} · {day.category} · {day.bed}
                </span>
                <span className="flex items-center gap-2 font-medium">
                  {NOT_CHARGED.includes(day.status) && (
                    <Badge variant="outline">{t("Not charged")}</Badge>
                  )}
                  {money(day.amount)}
                </span>
              </li>
            ))}
            <li className="flex justify-between px-4 py-2 font-semibold">
              <span>{t("Total")}</span>
              <span>{money(total)}</span>
            </li>
          </ul>
          <p className="text-sm text-muted-foreground">
            {t("Added to the patient's bill automatically each day.")}
          </p>
        </Section>
      )}
      {stays.some((row) => !row.active) && (
        <Section title={t("Earlier beds")}>
          <ul className="divide-y rounded-md border text-sm">
            {stays
              .filter((row) => !row.active)
              .map((row) => (
                <li key={row.start} className="px-4 py-2">
                  <span className="font-medium">{row.bed}</span>
                  {row.ward && ` · ${row.ward}`}
                  <span className="block text-muted-foreground">
                    {formatDateTime(row.start)} {t("to")}{" "}
                    {row.end ? formatDateTime(row.end) : ""}
                  </span>
                </li>
              ))}
          </ul>
        </Section>
      )}
      {choosing && (
        <MoveDialog encounter={encounter} onClose={() => setChoosing(false)} />
      )}
    </div>
  );
}

function MoveDialog({
  encounter,
  onClose,
}: {
  encounter: EncounterInfo;
  onClose: () => void;
}) {
  const t = useT();
  const [bed, setBed] = useState<Bed | null>(null);
  const give = useGiveBed(bed ?? { id: "", name: "" }, onClose);
  return (
    <BedPickerDialog
      patientId={encounter.patient.id}
      selected={bed}
      onSelect={setBed}
      onClose={onClose}
      confirm={t("Give this bed")}
      pending={give.isPending}
      onConfirm={() => give.mutate({ encounter: encounter.id })}
    />
  );
}

/** The map in a window, for choosing one bed for a known patient. */
export function BedPickerDialog({
  patientId,
  selected,
  onSelect,
  onClose,
  confirm,
  pending,
  onConfirm,
}: {
  patientId?: string;
  selected: Bed | null;
  onSelect: (bed: Bed) => void;
  onClose: () => void;
  confirm: string;
  pending: boolean;
  onConfirm: () => void;
}) {
  const t = useT();
  const [dates] = useState(todayDates);
  const [category, setCategory] = useState<Category>();
  const [gender, setGender] = useState<string | null>();
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="flex max-h-[92vh] flex-col sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle>{t("Choose a bed")}</DialogTitle>
          <DialogDescription>
            {t("Only green beds are free. The others cannot be chosen.")}
          </DialogDescription>
        </DialogHeader>
        <div className="@container min-h-0 grow overflow-y-auto p-1">
          <BedMap
            dates={dates}
            patientId={patientId}
            selected={selected?.id}
            onPick={(bed, board) => {
              onSelect(bed);
              setCategory(categoryOf(bed, board.categories));
              setGender(board.patient_gender);
            }}
          />
        </div>
        {selected && <WardWarning ward={selected.ward?.name} gender={gender} />}
        <DialogFooter className="items-center border-t pt-3">
          <p aria-live="polite" className="mr-auto text-sm">
            {selected ? (
              <>
                <span className="font-semibold">{selected.name}</span>
                {category &&
                  ` · ${category.name}${category.price ? ` · ${money(category.price)} ${t("a day")}` : ""}`}
              </>
            ) : (
              t("No bed chosen yet")
            )}
          </p>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button disabled={!selected || pending} onClick={onConfirm}>
            {confirm}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
