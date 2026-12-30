import { useMutation } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { toast } from "sonner";

import {
  BedPickerDialog,
  EncounterBed,
  type EncounterInfo,
} from "@/components/EncounterBed";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { carePath, request } from "@/lib/api";
import { BedsProvider, useBeds, useT } from "@/lib/beds";
import type { Bed } from "@/types";

interface PickerProps {
  facilityId: string;
  patientId?: string;
  /** CARE's own location record, which this add-on only passes along. */
  onChange: (bed: unknown) => void;
  trigger: ReactNode;
}

/** Replaces the plain list of beds in CARE's admission form. */
export function AdmissionBedPicker({
  facilityId,
  patientId,
  onChange,
  trigger,
}: PickerProps) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <span className="contents" onClick={() => setOpen(true)}>
        {trigger}
      </span>
      {open && (
        <BedsProvider facilityId={facilityId}>
          <Picker
            patientId={patientId}
            onChange={onChange}
            onClose={() => setOpen(false)}
          />
        </BedsProvider>
      )}
    </>
  );
}

function Picker({
  patientId,
  onChange,
  onClose,
}: {
  patientId?: string;
  onChange: (bed: unknown) => void;
  onClose: () => void;
}) {
  const t = useT();
  const { facilityId } = useBeds();
  const [bed, setBed] = useState<Bed | null>(null);
  const choose = useMutation({
    mutationFn: () =>
      request<unknown>(carePath(facilityId, `location/${bed!.id}/`)),
    onSuccess: (location) => {
      onChange(location);
      onClose();
    },
    onError: (error) => toast.error(error.message),
  });
  return (
    <BedPickerDialog
      patientId={patientId}
      selected={bed}
      onSelect={setBed}
      onClose={onClose}
      confirm={t("Use this bed")}
      pending={choose.isPending}
      onConfirm={() => choose.mutate()}
    />
  );
}

/** Replaces the "change bed" sheet that CARE opens from a patient's visit. */
export function EncounterBedSheet({
  encounter,
  open,
  onOpenChange,
  onMoreOptions,
}: {
  encounter: EncounterInfo;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onMoreOptions: () => void;
}) {
  if (!open) return null;
  return (
    <BedsProvider facilityId={encounter.facility.id}>
      <SheetBody
        encounter={encounter}
        onOpenChange={onOpenChange}
        onMoreOptions={onMoreOptions}
      />
    </BedsProvider>
  );
}

function SheetBody({
  encounter,
  onOpenChange,
  onMoreOptions,
}: {
  encounter: EncounterInfo;
  onOpenChange: (open: boolean) => void;
  onMoreOptions: () => void;
}) {
  const t = useT();
  return (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{encounter.patient.name}</DialogTitle>
        </DialogHeader>
        <EncounterBed encounter={encounter} />
        <Button variant="link" className="self-start px-0" onClick={onMoreOptions}>
          {t("More options: end the stay or plan a move")}
        </Button>
      </DialogContent>
    </Dialog>
  );
}
