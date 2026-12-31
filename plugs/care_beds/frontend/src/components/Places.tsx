import { useState } from "react";
import { toast } from "sonner";

import { Choice, Labelled } from "@/components/Common";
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
import { useT, useWrite } from "@/lib/beds";
import type { Setup } from "@/types";

export interface Place {
  id: string;
  name: string;
}

/** More beds in a ward, or a new ward with its first beds. */
export function AddBedsDialog({
  ward,
  setup,
  onClose,
}: {
  ward?: Setup["wards"][number];
  setup: Setup;
  onClose: () => void;
}) {
  const t = useT();
  const [name, setName] = useState("");
  const [inside, setInside] = useState(
    setup.places.length === 1 ? setup.places[0].id : "",
  );
  const [department, setDepartment] = useState("");
  const [count, setCount] = useState("");
  const [prefix, setPrefix] = useState("");
  const [category, setCategory] = useState("");
  const beds = Number(count || 0);
  const save = useWrite<void, { beds: string[] }>(
    () => ({
      path: "categories/add-beds/",
      body: {
        ...(ward
          ? { ward: ward.id }
          : {
              ward_name: name.trim(),
              inside: inside || null,
              departments: department ? [department] : [],
            }),
        count: beds,
        prefix: prefix.trim(),
        category: category || null,
      },
    }),
    (made) => {
      toast.success(
        made.beds.length
          ? t("Added: {{beds}}", {
              beds:
                made.beds.length > 3
                  ? `${made.beds[0]} – ${made.beds.at(-1)}`
                  : made.beds.join(", "),
            })
          : t("Ward added"),
      );
      onClose();
    },
  );
  const wrong = !Number.isInteger(beds) || beds < 0 || beds > 100;
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {ward ? t("Add beds to {{ward}}", { ward: ward.name }) : t("Add ward")}
          </DialogTitle>
        </DialogHeader>
        {!ward && (
          <>
            <Labelled text={t("Name of the ward")}>
              {(id) => (
                <Input
                  id={id}
                  maxLength={100}
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                />
              )}
            </Labelled>
            {setup.places.length > 0 && (
              <Labelled text={t("Building or floor")}>
                {(id) => (
                  <Choice
                    id={id}
                    value={inside}
                    onChange={setInside}
                    none={t("Not in a building")}
                    options={Object.fromEntries(
                      setup.places.map((place) => [place.id, place.name]),
                    )}
                  />
                )}
              </Labelled>
            )}
            <Labelled
              text={t("Department")}
              hint={t("Its doctors and nurses can open this ward. Without one, only top-level staff can.")}
            >
              {(id) => (
                <Choice
                  id={id}
                  value={department}
                  onChange={setDepartment}
                  none={t("Top-level staff only")}
                  options={Object.fromEntries(
                    setup.departments.map((item) => [item.id, item.name]),
                  )}
                />
              )}
            </Labelled>
          </>
        )}
        <Labelled text={t("How many beds")} hint={t("At most 100 at a time.")}>
          {(id) => (
            <Input
              id={id}
              type="number"
              min={ward ? 1 : 0}
              max={100}
              value={count}
              aria-invalid={wrong}
              onChange={(event) => setCount(event.target.value)}
            />
          )}
        </Labelled>
        <Labelled
          text={t("Bed names start with (optional)")}
          hint={t("For example ICU- gives ICU-01, ICU-02. Empty goes on from the last bed of the ward.")}
        >
          {(id) => (
            <Input
              id={id}
              maxLength={20}
              value={prefix}
              onChange={(event) => setPrefix(event.target.value)}
            />
          )}
        </Labelled>
        <Labelled text={t("Category")}>
          {(id) => (
            <Choice
              id={id}
              value={category}
              onChange={setCategory}
              none={ward ? t("Same as ward") : t("No category")}
              options={Object.fromEntries(
                setup.categories.map((item) => [item.id, item.name]),
              )}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={
              wrong || save.isPending || (ward ? beds < 1 : !name.trim())
            }
            onClick={() => save.mutate()}
          >
            {ward ? t("Add beds") : t("Add ward")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function RenameDialog({ place, onClose }: { place: Place; onClose: () => void }) {
  const t = useT();
  const [name, setName] = useState(place.name);
  const save = useWrite<void>(
    () => ({
      path: "categories/rename/",
      body: { location: place.id, name: name.trim() },
    }),
    onClose,
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("Rename {{name}}", { name: place.name })}</DialogTitle>
        </DialogHeader>
        <Labelled text={t("New name")}>
          {(id) => (
            <Input
              id={id}
              maxLength={100}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={!name.trim() || name.trim() === place.name || save.isPending}
            onClick={() => save.mutate()}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function RemoveDialog({ place, onClose }: { place: Place; onClose: () => void }) {
  const t = useT();
  const remove = useWrite<void>(
    () => ({ path: "categories/remove/", body: { location: place.id } }),
    onClose,
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("Remove {{name}}?", { name: place.name })}</DialogTitle>
          <DialogDescription>
            {t("It is no longer offered. Old stays and bills keep it. A bed with a patient or a booking cannot be removed.")}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            variant="destructive"
            disabled={remove.isPending}
            onClick={() => remove.mutate()}
          >
            {t("Remove")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
