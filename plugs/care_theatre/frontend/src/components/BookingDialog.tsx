import { useState } from "react";

import { Choice, ErrorState, Labelled } from "@/components/Common";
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
import { Input } from "@/components/ui/input";
import { theatrePath } from "@/lib/api";
import { toDateTimeInput } from "@/lib/format";
import { useApi, useT, useTheatre, useWrite } from "@/lib/theatre";
import type { Page, Room, SurgeryCase } from "@/types";

export function BookingDialog({ item }: { item: SurgeryCase }) {
  const t = useT();
  const { facilityId } = useTheatre();
  const [open, setOpen] = useState(false);
  const [room, setRoom] = useState(item.room?.id ?? "");
  const [start, setStart] = useState(
    item.scheduled_start ? toDateTimeInput(item.scheduled_start) : "",
  );
  const [end, setEnd] = useState(
    item.scheduled_end ? toDateTimeInput(item.scheduled_end) : "",
  );
  const rooms = useApi<Page<Room>>(
    theatrePath(facilityId, "rooms/?limit=200"),
    { enabled: open },
  );
  const book = useWrite<void>(
    () => ({
      path: `cases/${item.id}/schedule/`,
      body: {
        room,
        scheduled_start: new Date(start).toISOString(),
        scheduled_end: new Date(end).toISOString(),
      },
    }),
    () => setOpen(false),
  );
  const booked = item.status === "scheduled";
  const action = booked ? t("Change booking") : t("Book theatre");
  // Both are local "YYYY-MM-DDTHH:mm" strings, so text order is time order.
  const wrongOrder = !!start && !!end && end <= start;
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant={booked ? "outline" : "default"}>{action}</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{action}</DialogTitle>
          {booked && (
            <DialogDescription>
              {t("Changing the booking voids any preparation checklist already signed.")}
            </DialogDescription>
          )}
        </DialogHeader>
        {rooms.error && <ErrorState error={rooms.error} />}
        <Labelled text={t("Theatre")}>
          {(id) => (
            <Choice
              id={id}
              value={room}
              onChange={setRoom}
              options={Object.fromEntries(
                (rooms.data?.results ?? [])
                  .filter((r) => r.is_active)
                  .map((r) => [r.id, r.location.name]),
              )}
            />
          )}
        </Labelled>
        <Labelled text={t("Start")}>
          {(id) => (
            <Input
              id={id}
              type="datetime-local"
              value={start}
              onChange={(e) => setStart(e.target.value)}
            />
          )}
        </Labelled>
        <Labelled
          text={t("End")}
          hint={wrongOrder ? t("The end must be after the start.") : undefined}
        >
          {(id) => (
            <Input
              id={id}
              type="datetime-local"
              min={start}
              aria-invalid={wrongOrder}
              value={end}
              onChange={(e) => setEnd(e.target.value)}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)}>
            {t("Go back")}
          </Button>
          <Button
            disabled={!room || !start || !end || wrongOrder || book.isPending}
            onClick={() => book.mutate()}
          >
            {action}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
