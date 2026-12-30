import { useState } from "react";

import { Labelled } from "@/components/Common";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { useT } from "@/lib/payroll";

/** Confirms a step that is hard to undo and records why. */
export function ReasonDialog({
  action,
  destructive = false,
  size,
  note,
  pending,
  onConfirm,
}: {
  action: string;
  destructive?: boolean;
  size?: "sm";
  /** What will happen. */
  note?: string;
  pending: boolean;
  onConfirm: (reason: string) => void;
}) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant={destructive ? "destructive" : "outline"} size={size}>
          {action}
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{action}</DialogTitle>
          {note && <DialogDescription>{note}</DialogDescription>}
        </DialogHeader>
        <Labelled text={t("Reason")}>
          {(id) => (
            <Textarea
              id={id}
              maxLength={500}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)}>
            {t("Go back")}
          </Button>
          <Button
            variant={destructive ? "destructive-solid" : "default"}
            disabled={!reason.trim() || pending}
            onClick={() => {
              onConfirm(reason.trim());
              setOpen(false);
              setReason("");
            }}
          >
            {action}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
