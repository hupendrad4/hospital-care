import { useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Labelled } from "@/components/Common";
import { PatientChoice } from "@/components/PatientChoice";
import { ReasonDialog } from "@/components/ReasonDialog";
import { WardWarning } from "@/components/WardWarning";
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
import type { Dates } from "@/components/BedMap";
import { useBeds, useT, useWrite } from "@/lib/beds";
import { money, nights, period } from "@/lib/board";
import { formatDay } from "@/lib/format";
import type { Bed, Category } from "@/types";

/** What a free bed costs and offers, and the two ways of giving it to someone. */
export function BedDialog({
  bed,
  category,
  dates,
  isNow,
  onClose,
}: {
  bed: Bed;
  category?: Category;
  dates: Dates;
  isNow: boolean;
  onClose: () => void;
}) {
  const t = useT();
  const { config } = useBeds();
  const can = config.permissions;
  const mayGive = can.admit && isNow;
  const [mode, setMode] = useState<"now" | "book">(mayGive ? "now" : "book");
  const count = nights(dates.from, dates.to);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>
            {t("Bed")} {bed.name}
          </DialogTitle>
          <DialogDescription>
            {[bed.ward?.name, category?.name].filter(Boolean).join(" · ")}
          </DialogDescription>
        </DialogHeader>
        <div className="rounded-lg border bg-muted-background/50 p-3 text-sm">
          <p className="flex flex-wrap items-baseline justify-between gap-2">
            <span>
              {category?.price ? (
                <>
                  <span className="text-2xl font-bold">{money(category.price)}</span>{" "}
                  {t("a day")}
                  {category.taxed && ` ${t("plus tax")}`}
                </>
              ) : (
                t("No price set")
              )}
            </span>
            {category?.price && count > 1 && (
              <span className="font-medium">
                {t("{{count}} nights: about {{total}}", {
                  count,
                  total: money(Number(category.price) * count),
                })}
              </span>
            )}
          </p>
          {category && category.amenities.length > 0 && (
            <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
              {category.amenities.map((item) => (
                <li key={item} className="flex items-center gap-1">
                  <Check aria-hidden className="size-4 text-green-700" />
                  {item}
                </li>
              ))}
            </ul>
          )}
          {bed.bookings.map((booking) => (
            <p key={booking.id} className="mt-2 font-medium">
              {t("Booked from")} {formatDay(booking.start)} {t("to")}{" "}
              {formatDay(booking.end)}
            </p>
          ))}
        </div>
        {mayGive && can.book && (
          <div role="group" aria-label={t("What to do")} className="grid grid-cols-2 gap-2">
            <Button
              variant={mode === "now" ? "default" : "outline"}
              aria-pressed={mode === "now"}
              onClick={() => setMode("now")}
            >
              {t("Give to a patient now")}
            </Button>
            <Button
              variant={mode === "book" ? "default" : "outline"}
              aria-pressed={mode === "book"}
              onClick={() => setMode("book")}
            >
              {t("Book for these dates")}
            </Button>
          </div>
        )}
        {mode === "now" && mayGive ? (
          <GiveForm bed={bed} ward={bed.ward?.name} onDone={onClose} />
        ) : can.book ? (
          <BookForm bed={bed} dates={dates} onDone={onClose} />
        ) : (
          <p className="text-sm">{t("You can look at beds but not book them.")}</p>
        )}
        {can.set_status && isNow && <StatusActions bed={bed} onDone={onClose} />}
      </DialogContent>
    </Dialog>
  );
}

export function useGiveBed(bed: { id: string; name: string }, onDone: () => void) {
  const t = useT();
  const client = useQueryClient();
  return useWrite<{ encounter: string; booking?: string }>(
    (body) => ({ path: `beds/${bed.id}/assign/`, body }),
    () => {
      toast.success(t("Bed {{name}} given to the patient", { name: bed.name }));
      // CARE's own pages show the patient's bed too.
      void client.invalidateQueries();
      onDone();
    },
  );
}

export function GiveForm({
  bed,
  ward,
  booking,
  onDone,
}: {
  bed: { id: string; name: string };
  ward?: string;
  booking?: string;
  onDone: () => void;
}) {
  const t = useT();
  const [encounter, setEncounter] = useState("");
  const [gender, setGender] = useState("");
  const give = useGiveBed(bed, onDone);
  return (
    <>
      <PatientChoice
        value={encounter}
        onChange={(id, sex) => {
          setEncounter(id);
          setGender(sex);
        }}
      />
      <WardWarning ward={ward} gender={gender} />
      <DialogFooter>
        <Button
          disabled={!encounter || give.isPending}
          onClick={() => give.mutate({ encounter, booking })}
        >
          {t("Give this bed")}
        </Button>
      </DialogFooter>
    </>
  );
}

function BookForm({
  bed,
  dates,
  onDone,
}: {
  bed: Bed;
  dates: Dates;
  onDone: () => void;
}) {
  const t = useT();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [note, setNote] = useState("");
  const book = useWrite<void>(
    () => ({
      path: `beds/${bed.id}/book/`,
      body: {
        ...period(dates.from, dates.to),
        patient_name: name.trim(),
        phone_number: phone.trim(),
        note: note.trim(),
      },
    }),
    () => {
      toast.success(t("Bed {{name}} booked", { name: bed.name }));
      onDone();
    },
  );
  const ready = name.trim() && phone.replace(/\D/g, "").length >= 10;
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (ready) book.mutate();
      }}
    >
      <p className="text-sm font-medium">
        {formatDay(`${dates.from}T00:00`)} {t("to")} {formatDay(`${dates.to}T00:00`)},{" "}
        {t("until 10 in the morning")}
        <span className="font-normal text-muted-foreground">
          {" "}
          ({t("change the dates at the top of the board")})
        </span>
      </p>
      <Labelled text={t("Patient's name")}>
        {(id) => (
          <Input
            id={id}
            maxLength={200}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        )}
      </Labelled>
      <Labelled
        text={t("Phone number")}
        hint={t("Use the number the patient is registered with, so the bed is kept for them.")}
      >
        {(id) => (
          <Input
            id={id}
            type="tel"
            maxLength={20}
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
          />
        )}
      </Labelled>
      <Labelled text={t("Note (optional)")}>
        {(id) => (
          <Input
            id={id}
            maxLength={500}
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
        )}
      </Labelled>
      <DialogFooter>
        <Button type="submit" disabled={!ready || book.isPending}>
          {t("Book this bed")}
        </Button>
      </DialogFooter>
    </form>
  );
}

function StatusActions({ bed, onDone }: { bed: Bed; onDone: () => void }) {
  const t = useT();
  const change = useWrite<{ status: string; reason?: string }>(
    (body) => ({ path: `beds/${bed.id}/status/`, body }),
    onDone,
  );
  return (
    <div className="flex flex-wrap items-center gap-2 border-t pt-3">
      <Button
        variant="outline"
        size="sm"
        disabled={change.isPending}
        onClick={() => change.mutate({ status: "cleaning" })}
      >
        {t("Send for cleaning")}
      </Button>
      <ReasonDialog
        action={t("Take out of use")}
        size="sm"
        pending={change.isPending}
        onConfirm={(reason) => change.mutate({ status: "out_of_use", reason })}
      />
    </div>
  );
}
