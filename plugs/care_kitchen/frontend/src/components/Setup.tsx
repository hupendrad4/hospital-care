import { useState } from "react";
import { toast } from "sonner";

import { Choice, ErrorState, Labelled, Loading, Section } from "@/components/Common";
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
import { kitchenPath } from "@/lib/api";
import { useApi, useKitchen, useT, useWrite } from "@/lib/kitchen";
import { clock, rupees } from "@/lib/meals";
import type { Named, Setup, SetupMeal } from "@/types";

type MealDraft = Pick<
  SetupMeal,
  "name" | "serve_time" | "cutoff_time" | "visitor_price"
> & { id?: string };
type DietDraft = { id?: string; name: string };

export function SetupView() {
  const t = useT();
  const { facilityId } = useKitchen();
  const [diet, setDiet] = useState<DietDraft | null>(null);
  const [meal, setMeal] = useState<MealDraft | null>(null);
  const setup = useApi<Setup>(kitchenPath(facilityId, "setup/"));
  if (setup.error)
    return <ErrorState error={setup.error} retry={() => void setup.refetch()} />;
  if (!setup.data) return <Loading />;
  const { diets, meals, prices } = setup.data;
  return (
    <>
      <Section
        title={t("Meal times")}
        actions={
          <Button
            size="sm"
            onClick={() =>
              setMeal({ name: "", serve_time: "", cutoff_time: "", visitor_price: null })
            }
          >
            {t("Add a meal")}
          </Button>
        }
      >
        {!meals.length && <p className="text-sm">{t("No meal times yet.")}</p>}
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(16rem,1fr))] gap-3">
          {meals.map((item) => (
            <li
              key={item.id}
              className="flex items-start justify-between gap-2 rounded-lg border bg-card p-3 text-sm"
            >
              <div>
                <b className="block">
                  {item.name}, {clock(item.serve_time)}
                </b>
                <p>
                  {item.cutoff_time > item.serve_time
                    ? t("Cut-off {{time}} the evening before", { time: clock(item.cutoff_time) })
                    : t("Cut-off {{time}}", { time: clock(item.cutoff_time) })}
                </p>
                <p>
                  {item.price
                    ? t("Visitor meal {{price}}, plus any tax", { price: rupees(item.price) })
                    : item.visitor_price
                      ? t("The chosen price is no longer in use, so visitor meals are not charged")
                      : t("Visitor meals are not charged")}
                </p>
              </div>
              <Button
                size="sm"
                variant="outline"
                aria-label={`${t("Change")}: ${item.name}`}
                onClick={() => setMeal(item)}
              >
                {t("Change")}
              </Button>
            </li>
          ))}
        </ul>
      </Section>
      <Section
        title={t("Diets")}
        actions={
          <Button size="sm" onClick={() => setDiet({ name: "" })}>
            {t("Add a diet")}
          </Button>
        }
      >
        <p className="text-sm text-muted-foreground">
          {t("Doctors and nurses choose from this list. Vegetarian, egg or Jain is chosen separately.")}
        </p>
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(14rem,1fr))] gap-3">
          {diets.map((item) => (
            <li
              key={item.id}
              className="flex items-center justify-between gap-2 rounded-lg border bg-card p-3 text-sm"
            >
              <b className="min-w-0 [overflow-wrap:anywhere]">{item.name}</b>
              <Button
                size="sm"
                variant="outline"
                aria-label={`${t("Change")}: ${item.name}`}
                onClick={() => setDiet(item)}
              >
                {t("Change")}
              </Button>
            </li>
          ))}
        </ul>
      </Section>
      {diet && <DietDialog diet={diet} onClose={() => setDiet(null)} />}
      {meal && (
        <MealDialog meal={meal} prices={prices} onClose={() => setMeal(null)} />
      )}
    </>
  );
}

function useSave(path: "diets" | "meals", onClose: () => void) {
  const t = useT();
  const done = () => {
    toast.success(t("Saved"));
    onClose();
  };
  const save = useWrite(
    ({ id, ...body }: Partial<Named>) => ({
      path: id ? `${path}/${id}/` : `${path}/`,
      method: id ? "PUT" : "POST",
      body,
    }),
    done,
  );
  const remove = useWrite(
    (id: string) => ({ path: `${path}/${id}/`, method: "DELETE" }),
    done,
  );
  return { save, remove };
}

function DietDialog({ diet, onClose }: { diet: DietDraft; onClose: () => void }) {
  const t = useT();
  const [name, setName] = useState(diet.name);
  const { save, remove } = useSave("diets", onClose);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{diet.id ? t("Change diet") : t("Add a diet")}</DialogTitle>
          <DialogDescription>
            {t("This is for new diet orders. Patients already on a diet keep it as it is.")}
          </DialogDescription>
        </DialogHeader>
        <Labelled text={t("Name")}>
          {(id) => (
            <Input
              id={id}
              maxLength={60}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          )}
        </Labelled>
        <DialogFooter>
          {diet.id && (
            <Button
              variant="destructive"
              disabled={remove.isPending}
              onClick={() => remove.mutate(diet.id!)}
            >
              {t("Stop using this diet")}
            </Button>
          )}
          <Button
            disabled={!name.trim() || save.isPending}
            onClick={() => save.mutate({ id: diet.id, name })}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function MealDialog({
  meal,
  prices,
  onClose,
}: {
  meal: MealDraft;
  prices: Setup["prices"];
  onClose: () => void;
}) {
  const t = useT();
  const [draft, setDraft] = useState(meal);
  const { save, remove } = useSave("meals", onClose);
  const set = (change: Partial<MealDraft>) => setDraft({ ...draft, ...change });
  const options = Object.fromEntries(
    prices.map(({ id, title, price }) => [
      id,
      price ? `${title}, ${rupees(price)}` : title,
    ]),
  );
  if (meal.visitor_price && !options[meal.visitor_price])
    options[meal.visitor_price] = t("A price no longer in use");
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{meal.id ? t("Change meal") : t("Add a meal")}</DialogTitle>
          <DialogDescription>
            {t("The cut-off is when the kitchen starts. Later changes still reach the kitchen, but are marked as late.")}
          </DialogDescription>
        </DialogHeader>
        <Labelled text={t("Name")}>
          {(id) => (
            <Input
              id={id}
              maxLength={40}
              value={draft.name}
              onChange={(event) => set({ name: event.target.value })}
            />
          )}
        </Labelled>
        <div className="grid grid-cols-2 gap-3">
          <Labelled text={t("Served at")}>
            {(id) => (
              <Input
                id={id}
                type="time"
                value={draft.serve_time}
                onChange={(event) => set({ serve_time: event.target.value })}
              />
            )}
          </Labelled>
          <Labelled
            text={t("Cut-off for changes")}
            hint={
              draft.serve_time && draft.cutoff_time > draft.serve_time
                ? t("On the evening before")
                : undefined
            }
          >
            {(id) => (
              <Input
                id={id}
                type="time"
                value={draft.cutoff_time}
                onChange={(event) => set({ cutoff_time: event.target.value })}
              />
            )}
          </Labelled>
        </div>
        <Labelled
          text={t("Price of a visitor's meal")}
          hint={t("From the hospital's price list. It is added to the patient's bill on delivery.")}
        >
          {(id) => (
            <Choice
              id={id}
              value={draft.visitor_price ?? ""}
              onChange={(price) => set({ visitor_price: price || null })}
              none={t("Do not charge")}
              options={options}
            />
          )}
        </Labelled>
        <DialogFooter>
          {meal.id && (
            <Button
              variant="destructive"
              disabled={remove.isPending}
              onClick={() => remove.mutate(meal.id!)}
            >
              {t("Stop serving this meal")}
            </Button>
          )}
          <Button
            disabled={
              !draft.name.trim() ||
              !draft.serve_time ||
              !draft.cutoff_time ||
              save.isPending
            }
            onClick={() => {
              const { id, name, serve_time, cutoff_time, visitor_price } = draft;
              const body = { id, name, serve_time, cutoff_time, visitor_price };
              save.mutate(body);
            }}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
