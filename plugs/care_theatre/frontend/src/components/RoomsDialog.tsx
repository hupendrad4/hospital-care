import { useState } from "react";

import { Choice, ErrorState, Labelled } from "@/components/Common";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { carePath, theatrePath } from "@/lib/api";
import { useApi, useT, useTheatre, useWrite } from "@/lib/theatre";
import type { CareLocation, Page, Room } from "@/types";

export function RoomsDialog() {
  const t = useT();
  const { facilityId } = useTheatre();
  const [open, setOpen] = useState(false);
  const [location, setLocation] = useState("");
  const rooms = useApi<Page<Room>>(theatrePath(facilityId, "rooms/?limit=200"));
  const locations = useApi<Page<CareLocation>>(
    carePath(facilityId, "location/?limit=200&status=active&mode=kind"),
    { enabled: open },
  );
  const add = useWrite(
    (id: string) => ({ path: "rooms/", body: { location: id } }),
    () => setLocation(""),
  );
  const toggle = useWrite((room: Room) => ({
    path: `rooms/${room.id}/`,
    method: "PUT",
    body: { is_active: !room.is_active },
  }));
  const used = new Set(rooms.data?.results.map((room) => room.location.id));
  const options = Object.fromEntries(
    (locations.data?.results ?? [])
      .filter((item) => item.form !== "bd" && !used.has(item.id))
      .map((item) => [item.id, item.name]),
  );
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline">{t("Set up theatres")}</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("Set up theatres")}</DialogTitle>
          <DialogDescription>
            {t("A theatre is one of this facility's locations. Add or rename locations in facility settings.")}
          </DialogDescription>
        </DialogHeader>
        {rooms.error && <ErrorState error={rooms.error} />}
        {locations.error && <ErrorState error={locations.error} />}
        <ul className="divide-y rounded-md border">
          {rooms.data?.results.map((room) => (
            <li
              key={room.id}
              className="flex min-h-11 items-center justify-between gap-2 px-3 py-2"
            >
              <span className="text-sm">{room.location.name}</span>
              <Button
                variant="outline"
                size="sm"
                disabled={toggle.isPending}
                onClick={() => toggle.mutate(room)}
              >
                {room.is_active ? t("Stop using") : t("Use again")}
              </Button>
            </li>
          ))}
        </ul>
        <Labelled text={t("Location to add")}>
          {(id) => (
            <Choice
              id={id}
              value={location}
              onChange={setLocation}
              options={options}
            />
          )}
        </Labelled>
        <Button
          disabled={!location || add.isPending}
          onClick={() => add.mutate(location)}
        >
          {t("Add theatre")}
        </Button>
      </DialogContent>
    </Dialog>
  );
}
