import { useState } from "react";

import {
  Choice,
  ErrorState,
  Labelled,
  Loading,
  PageShell,
  Section,
} from "@/components/Common";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { bedsPath } from "@/lib/api";
import { useApi, useBeds, useT, useWrite } from "@/lib/beds";
import { COLORS, money } from "@/lib/board";
import type { Category, Setup } from "@/types";

export function SetupPage() {
  const t = useT();
  const { facilityId } = useBeds();
  const setup = useApi<Setup>(bedsPath(facilityId, "categories/"));
  const [editing, setEditing] = useState<Category | "new" | null>(null);
  const place = useWrite<{ location: string; category: string | null }>(
    (body) => ({ path: "categories/place/", body }),
  );
  const data = setup.data;
  const names = Object.fromEntries(
    (data?.categories ?? []).map((c) => [c.id, c.name]),
  );
  return (
    <PageShell
      title={t("Bed categories and prices")}
      back={{ to: `/facility/${facilityId}/beds`, text: t("Beds") }}
      actions={
        <Button onClick={() => setEditing("new")}>{t("Add category")}</Button>
      }
    >
      {setup.error ? (
        <ErrorState error={setup.error} retry={() => void setup.refetch()} />
      ) : !data ? (
        <Loading />
      ) : (
        <>
          <Section title={t("Categories")}>
            <ul className="divide-y rounded-md border text-sm">
              {data.categories.map((item) => (
                <li
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
                >
                  <div>
                    <p className="font-medium">
                      {item.name} ·{" "}
                      {item.price
                        ? `${money(item.price)} ${t("a day")}`
                        : t("No price set")}
                    </p>
                    <p className="text-muted-foreground">
                      {item.amenities.join(" · ")}
                    </p>
                  </div>
                  <Button size="sm" variant="outline" onClick={() => setEditing(item)}>
                    {t("Edit")}
                  </Button>
                </li>
              ))}
            </ul>
          </Section>
          <Section title={t("Which beds are in which category")}>
            <p className="text-sm text-muted-foreground">
              {t("A bed uses its ward's category unless you choose another one for it.")}
            </p>
            {data.wards.map((ward) => (
              <details key={ward.id} className="rounded-md border px-4 py-3 text-sm">
                <summary className="cursor-pointer font-medium">
                  {ward.name}
                  <span className="font-normal text-muted-foreground">
                    {" "}
                    · {t("{{count}} beds", { count: ward.beds.length })} ·{" "}
                    {ward.category ? names[ward.category] : t("No category")}
                  </span>
                </summary>
                <div className="mt-3 grid gap-3 @lg:grid-cols-2 @4xl:grid-cols-3">
                  <Labelled text={t("Whole ward")}>
                    {(id) => (
                      <Choice
                        id={id}
                        value={ward.category ?? ""}
                        none={t("No category")}
                        options={names}
                        disabled={place.isPending}
                        onChange={(value) =>
                          place.mutate({ location: ward.id, category: value || null })
                        }
                      />
                    )}
                  </Labelled>
                  {ward.beds.map((bed) => (
                    <Labelled key={bed.id} text={bed.name}>
                      {(id) => (
                        <Choice
                          id={id}
                          value={bed.category ?? ""}
                          none={t("Same as ward")}
                          options={names}
                          disabled={place.isPending}
                          onChange={(value) =>
                            place.mutate({ location: bed.id, category: value || null })
                          }
                        />
                      )}
                    </Labelled>
                  ))}
                </div>
              </details>
            ))}
          </Section>
          {editing && (
            <CategoryDialog
              item={editing === "new" ? null : editing}
              setup={data}
              onClose={() => setEditing(null)}
            />
          )}
        </>
      )}
    </PageShell>
  );
}

function CategoryDialog({
  item,
  setup,
  onClose,
}: {
  item: Category | null;
  setup: Setup;
  onClose: () => void;
}) {
  const t = useT();
  const [name, setName] = useState(item?.name ?? "");
  const [description, setDescription] = useState(item?.description ?? "");
  const [amenities, setAmenities] = useState(item?.amenities.join(", ") ?? "");
  const [color, setColor] = useState(item?.color ?? "slate");
  const [price, setPrice] = useState(item?.charge_definition ?? "");
  const save = useWrite<void>(
    () => ({
      path: item ? `categories/${item.id}/` : "categories/",
      method: item ? "PUT" : "POST",
      body: {
        name: name.trim(),
        description: description.trim(),
        amenities: amenities.split(",").map((a) => a.trim()).filter(Boolean),
        color,
        sort_index: item?.sort_index ?? setup.categories.length,
        charge_definition: price || null,
      },
    }),
    onClose,
  );
  const text = (
    label: string,
    value: string,
    onChange: (value: string) => void,
    hint?: string,
  ) => (
    <Labelled text={label} hint={hint}>
      {(id) => (
        <Input id={id} value={value} onChange={(e) => onChange(e.target.value)} />
      )}
    </Labelled>
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{item ? t("Edit category") : t("Add category")}</DialogTitle>
        </DialogHeader>
        {text(t("Name"), name, setName)}
        {text(t("Description"), description, setDescription)}
        {text(t("What the patient gets"), amenities, setAmenities, t("Separate with commas, for example: AC, TV, Meals"))}
        <Labelled
          text={t("Price from the price list")}
          hint={t("Charged automatically for each day. Change amounts in Settings, Charge item definitions.")}
        >
          {(id) => (
            <Choice
              id={id}
              value={price}
              onChange={setPrice}
              none={t("No price, not charged")}
              options={Object.fromEntries(
                setup.prices.map((p) => [
                  p.id,
                  `${p.title}${p.price ? ` (${money(p.price)})` : ""}`,
                ]),
              )}
            />
          )}
        </Labelled>
        <Labelled text={t("Colour")}>
          {(id) => (
            <Choice
              id={id}
              value={color}
              onChange={setColor}
              options={Object.fromEntries(
                Object.keys(COLORS).map((key) => [
                  key,
                  key[0].toUpperCase() + key.slice(1),
                ]),
              )}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button disabled={!name.trim() || save.isPending} onClick={() => save.mutate()}>
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
