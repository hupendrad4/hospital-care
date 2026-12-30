import { useState } from "react";

import { Section } from "@/components/Common";
import { GiveForm } from "@/components/BedDialog";
import { ReasonDialog } from "@/components/ReasonDialog";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useBeds, useT, useWrite } from "@/lib/beds";
import { STATE } from "@/lib/board";
import { formatDate, formatDay, toDateInput } from "@/lib/format";
import type { Bed, Board, Booking } from "@/types";

/** The beds that cannot be pressed on the map, and what can be done about them. */
export function Lists({ board }: { board: Board }) {
  const { config } = useBeds();
  return (
    <>
      {config.permissions.book && <Bookings board={board} />}
      <NotReady board={board} />
    </>
  );
}

function Bookings({ board }: { board: Board }) {
  const t = useT();
  const { config } = useBeds();
  const [admit, setAdmit] = useState<{ bed: Bed; booking: Booking } | null>(null);
  const cancel = useWrite<{ id: string; reason: string }>(({ id, reason }) => ({
    path: `bookings/${id}/cancel/`,
    body: { reason },
  }));
  const rows = board.beds
    .flatMap((bed) => bed.bookings.map((booking) => ({ bed, booking })))
    .sort((a, b) => a.booking.start.localeCompare(b.booking.start));
  if (rows.length === 0) return null;
  return (
    <Section title={t("Bookings")}>
      <ul className="divide-y rounded-md border text-sm">
        {rows.map(({ bed, booking }) => (
          <li
            key={booking.id}
            className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
          >
            <div>
              <p className="font-medium">
                {bed.name} · {booking.patient_name}
              </p>
              <p className="text-muted-foreground">
                {formatDay(booking.start)} {t("to")} {formatDate(booking.end)} ·{" "}
                {booking.phone_number}
                {booking.note && ` · ${booking.note}`}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {config.permissions.admit &&
                toDateInput(new Date(booking.start)) <= toDateInput(new Date()) &&
                (bed.state === "reserved" || bed.state === "free") && (
                  <Button size="sm" onClick={() => setAdmit({ bed, booking })}>
                    {t("Patient has arrived")}
                  </Button>
                )}
              <ReasonDialog
                action={t("Cancel booking")}
                destructive
                size="sm"
                pending={cancel.isPending}
                onConfirm={(reason) => cancel.mutate({ id: booking.id, reason })}
              />
            </div>
          </li>
        ))}
      </ul>
      {admit && (
        <Dialog open onOpenChange={(open) => !open && setAdmit(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>
                {t("Bed")} {admit.bed.name} · {admit.booking.patient_name}
              </DialogTitle>
              <DialogDescription>
                {t("Choose this person from the patients now in the hospital.")}
              </DialogDescription>
            </DialogHeader>
            <GiveForm
              bed={admit.bed}
              ward={admit.bed.ward?.name}
              booking={admit.booking.id}
              onDone={() => setAdmit(null)}
            />
          </DialogContent>
        </Dialog>
      )}
    </Section>
  );
}

function NotReady({ board }: { board: Board }) {
  const t = useT();
  const { config } = useBeds();
  const ready = useWrite<string>((id) => ({
    path: `beds/${id}/status/`,
    body: { status: "free" },
  }));
  const rows = board.beds.filter(
    (bed) => bed.state === "cleaning" || bed.state === "out_of_use",
  );
  if (rows.length === 0) return null;
  return (
    <Section title={t("Beds not ready")}>
      <ul className="divide-y rounded-md border text-sm">
        {rows.map((bed) => (
          <li
            key={bed.id}
            className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
          >
            <p>
              <span className="font-medium">{bed.name}</span>
              <span className="text-muted-foreground">
                {" "}
                · {[bed.ward?.name, t(STATE[bed.state].text), bed.reason]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            </p>
            {config.permissions.set_status && (
              <Button
                size="sm"
                variant="outline"
                disabled={ready.isPending}
                onClick={() => ready.mutate(bed.id)}
              >
                {bed.state === "cleaning"
                  ? t("Cleaned, mark ready")
                  : t("Put back in use")}
              </Button>
            )}
          </li>
        ))}
      </ul>
    </Section>
  );
}
