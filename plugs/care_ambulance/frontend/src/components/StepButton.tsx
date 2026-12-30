import { TriangleAlert } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Labelled } from "@/components/Common";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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
import { Textarea } from "@/components/ui/textarea";
import { useT, useWrite } from "@/lib/ambulance";
import { DO_STEP, nextStep, STATUS } from "@/lib/trips";
import type { FullTrip } from "@/types";

/** The one button for what happens next on a trip. */
export function StepButton({ trip }: { trip: FullTrip }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const step = nextStep(trip.status);
  const send = useWrite(
    (body: { odometer?: number; expired_reason?: string }) => ({
      path: `trips/${trip.id}/step/`,
      body: { step, ...body },
    }),
    () => {
      toast.success(step ? t(STATUS[step]) : t("Saved"));
      setOpen(false);
    },
  );
  if (!step || step === "assigned") return null;
  const asks = step === "left" || step === "finished";
  return (
    <>
      <Button
        disabled={send.isPending}
        onClick={() => (asks ? setOpen(true) : send.mutate({}))}
      >
        {t(DO_STEP[step]!)}
      </Button>
      {open && asks && (
        <ReadingDialog
          trip={trip}
          title={t(DO_STEP[step]!)}
          leaving={step === "left"}
          pending={send.isPending}
          onClose={() => setOpen(false)}
          onSave={send.mutate}
        />
      )}
    </>
  );
}

function ReadingDialog({
  trip,
  title,
  leaving,
  pending,
  onClose,
  onSave,
}: {
  trip: FullTrip;
  title: string;
  leaving: boolean;
  pending: boolean;
  onClose: () => void;
  onSave: (body: { odometer: number; expired_reason?: string }) => void;
}) {
  const t = useT();
  const least = (leaving ? trip.last_reading : trip.odometer_start) ?? 0;
  const [value, setValue] = useState(leaving ? String(least) : "");
  const [reason, setReason] = useState("");
  const reading = Number(value);
  const wrong = value !== "" && reading < least;
  const needsReason = leaving && trip.needs_reason;
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{trip.vehicle?.registration}</DialogDescription>
        </DialogHeader>
        {needsReason && (
          <>
            <Alert variant="destructive">
              <TriangleAlert />
              <AlertTitle>{t("This vehicle is out of date")}</AlertTitle>
              <AlertDescription>
                {t("Its insurance, a certificate or its service has run out. Use it only if you must.")}
              </AlertDescription>
            </Alert>
            <Labelled text={t("Why it is used anyway")}>
              {(id) => (
                <Textarea
                  id={id}
                  maxLength={500}
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                />
              )}
            </Labelled>
          </>
        )}
        <Labelled
          text={t("Odometer reading now (km)")}
          hint={
            wrong
              ? t("Must be at least {{km}} km", { km: least })
              : leaving
                ? t("Last reading: {{km}} km", { km: least })
                : value
                  ? t("Distance: {{km}} km", { km: reading - least })
                  : t("At the start it was {{km}} km", { km: least })
          }
        >
          {(id) => (
            <Input
              id={id}
              type="number"
              inputMode="numeric"
              min={least}
              aria-invalid={wrong}
              value={value}
              onChange={(event) => setValue(event.target.value)}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={
              value === "" || wrong || pending || (needsReason && !reason.trim())
            }
            onClick={() =>
              onSave({
                odometer: reading,
                ...(needsReason ? { expired_reason: reason.trim() } : {}),
              })
            }
          >
            {title}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
