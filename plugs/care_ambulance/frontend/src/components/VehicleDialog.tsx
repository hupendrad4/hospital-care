import { useState } from "react";
import { toast } from "sonner";

import { Labelled } from "@/components/Common";
import { PaperNotes } from "@/components/PaperNotes";
import { ReasonDialog } from "@/components/ReasonDialog";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useAmbulance, useT, useWrite } from "@/lib/ambulance";
import { formatDate, formatDateTime } from "@/lib/format";
import { PAPER, PAPERS, TILE, tileState, VEHICLE_KIND } from "@/lib/trips";
import type { BoardVehicle } from "@/types";

/** One vehicle from the board: its papers, equipment check and state. */
export function VehicleDialog({
  vehicle,
  now,
  onClose,
}: {
  vehicle: BoardVehicle;
  now: string;
  onClose: () => void;
}) {
  const t = useT();
  const can = useAmbulance().config.permissions;
  const [missing, setMissing] = useState(vehicle.missing);
  const send = useWrite(
    ({ what, ...body }: { what: "state" | "equipment" } & Record<string, unknown>) => ({
      path: `vehicles/${vehicle.id}/${what}/`,
      body,
    }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  const setState = can.run || can.manage;
  const check = setState || can.own;
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{vehicle.registration}</DialogTitle>
          <DialogDescription>
            {t(VEHICLE_KIND[vehicle.kind])} · {t(TILE[tileState(vehicle, now)].text)}
            {vehicle.state_reason && ` (${vehicle.state_reason})`}
          </DialogDescription>
        </DialogHeader>
        <div className="text-sm">
          <PaperNotes papers={vehicle.papers} />
        </div>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-sm">
          {PAPERS.map((paper) => (
            <div key={paper} className="contents">
              <dt className="text-muted-foreground">{t(PAPER[paper])}</dt>
              <dd>
                {vehicle[paper]
                  ? `${t("until")} ${formatDate(vehicle[paper]!)}`
                  : t("No date entered")}
              </dd>
            </div>
          ))}
          <dt className="text-muted-foreground">{t("Odometer")}</dt>
          <dd>{vehicle.odometer} km</dd>
        </dl>
        <fieldset className="text-sm">
          <legend className="mb-1 font-medium">{t("Equipment in the vehicle")}</legend>
          <p className="mb-2 text-muted-foreground">
            {vehicle.checked_at
              ? t("Last checked {{when}} by {{name}}", {
                  when: formatDateTime(vehicle.checked_at),
                  name: vehicle.checked_by,
                })
              : t("Never checked")}
          </p>
          {!vehicle.equipment.length && (
            <p>{t("No equipment list yet. An administrator adds it in Settings.")}</p>
          )}
          {vehicle.equipment.map((item) => (
            <label key={item} className="flex items-center gap-2 py-1">
              <input
                type="checkbox"
                className="size-4 accent-primary-700"
                disabled={!check}
                checked={!missing.includes(item)}
                onChange={(event) =>
                  setMissing(
                    event.target.checked
                      ? missing.filter((name) => name !== item)
                      : [...missing, item],
                  )
                }
              />
              {item}
              {missing.includes(item) && <b>({t("missing")})</b>}
            </label>
          ))}
        </fieldset>
        {check && vehicle.equipment.length > 0 && (
          <Button
            className="self-start"
            disabled={send.isPending}
            onClick={() => send.mutate({ what: "equipment", missing })}
          >
            {t("Save equipment check")}
          </Button>
        )}
        {setState && !vehicle.trip && (
          <Labelled text={t("Change state")}>
            {(id) => (
              <div id={id} className="flex flex-wrap gap-2">
                {vehicle.state !== "available" && (
                  <Button
                    size="sm"
                    disabled={send.isPending}
                    onClick={() => send.mutate({ what: "state", state: "available" })}
                  >
                    {t("Make available")}
                  </Button>
                )}
                {vehicle.state !== "servicing" && (
                  <ReasonDialog
                    action={t("Send for service")}
                    size="sm"
                    pending={send.isPending}
                    onConfirm={(reason) =>
                      send.mutate({ what: "state", state: "servicing", reason })
                    }
                  />
                )}
                {vehicle.state !== "out_of_use" && (
                  <ReasonDialog
                    action={t("Take out of use")}
                    size="sm"
                    destructive
                    pending={send.isPending}
                    onConfirm={(reason) =>
                      send.mutate({ what: "state", state: "out_of_use", reason })
                    }
                  />
                )}
              </div>
            )}
          </Labelled>
        )}
      </DialogContent>
    </Dialog>
  );
}
