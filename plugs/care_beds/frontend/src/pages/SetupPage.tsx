import { Pencil, Trash2 } from "lucide-react";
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
import { AddBedsDialog, RemoveDialog, RenameDialog } from "@/components/Places";
import type { Place } from "@/components/Places";

export function SetupPage() {
  const t = useT();
  const { facilityId } = useBeds();
  const setup = useApi<Setup>(bedsPath(facilityId, "categories/"));
  const [editing, setEditing] = useState<Category | "new" | null>(null);
  const [adding, setAdding] = useState<string | null>(null);
  const [renaming, setRenaming] = useState<Place | null>(null);
  const [removing, setRemoving] = useState<Place | null>(null);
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
        <>
          {data?.permissions.places && (
            <Button variant="outline" onClick={() => setAdding("")}>
              {t("Add ward")}
            </Button>
          )}
          <Button onClick={() => setEditing("new")}>{t("Add category")}</Button>
        </>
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
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setEditing(item)}
                  >
                    {t("Edit")}
                  </Button>
                </li>
              ))}
            </ul>
          </Section>
          <Section title={t("Wards and beds")}>
            <p className="text-sm text-muted-foreground">
              {t(
                "A bed uses its ward's category unless you choose another one for it.",
              )}
            </p>
            {data.wards.map((ward) => (
              <details
                key={ward.id}
                className="rounded-md border px-4 py-3 text-sm"
              >
                <summary className="cursor-pointer font-medium">
                  {ward.name}
                  <span className="font-normal text-muted-foreground">
                    {" "}
                    · {t("{{count}} beds", { count: ward.beds.length })} ·{" "}
                    {ward.category ? names[ward.category] : t("No category")}
                  </span>
                </summary>
                {data.permissions.places && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Button size="sm" onClick={() => setAdding(ward.id)}>
                      {t("Add beds")}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        setRenaming({ id: ward.id, name: ward.name })
                      }
                    >
                      {t("Rename ward")}
                    </Button>
                    {!ward.beds.length && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          setRemoving({ id: ward.id, name: ward.name })
                        }
                      >
                        {t("Remove ward")}
                      </Button>
                    )}
                  </div>
                )}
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
                          place.mutate({
                            location: ward.id,
                            category: value || null,
                          })
                        }
                      />
                    )}
                  </Labelled>
                  {ward.beds.map((bed) => (
                    <Labelled key={bed.id} text={bed.name}>
                      {(id) => (
                        <div className="flex items-center gap-1">
                          <div className="min-w-0 grow">
                            <Choice
                              id={id}
                              value={bed.category ?? ""}
                              none={t("Same as ward")}
                              options={names}
                              disabled={place.isPending}
                              onChange={(value) =>
                                place.mutate({
                                  location: bed.id,
                                  category: value || null,
                                })
                              }
                            />
                          </div>
                          {data.permissions.places && (
                            <>
                              <Button
                                size="icon"
                                variant="ghost"
                                aria-label={t("Rename {{name}}", {
                                  name: bed.name,
                                })}
                                onClick={() => setRenaming(bed)}
                              >
                                <Pencil aria-hidden="true" />
                              </Button>
                              <Button
                                size="icon"
                                variant="ghost"
                                aria-label={t("Remove {{name}}", {
                                  name: bed.name,
                                })}
                                onClick={() => setRemoving(bed)}
                              >
                                <Trash2 aria-hidden="true" />
                              </Button>
                            </>
                          )}
                        </div>
                      )}
                    </Labelled>
                  ))}
                </div>
              </details>
            ))}
          </Section>
          {adding !== null && (
            <AddBedsDialog
              ward={data.wards.find((ward) => ward.id === adding)}
              setup={data}
              onClose={() => setAdding(null)}
            />
          )}
          {renaming && (
            <RenameDialog place={renaming} onClose={() => setRenaming(null)} />
          )}
          {removing && (
            <RemoveDialog place={removing} onClose={() => setRemoving(null)} />
          )}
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
  const [link, setLink] = useState(item?.charge_definition ?? "");
  const [amount, setAmount] = useState(item?.price ?? "");
  const mayPrice = setup.permissions.price;
  const priceOf = (id: string) =>
    setup.prices.find((p) => p.id === id)?.price ?? "";
  const changed =
    mayPrice &&
    amount !== "" &&
    (!link || Number(amount) !== Number(priceOf(link)));
  const wrong = amount !== "" && !/^\d+(\.\d{1,2})?$/.test(amount.trim());
  const save = useWrite<void>(
    () => ({
      path: item ? `categories/${item.id}/` : "categories/",
      method: item ? "PUT" : "POST",
      body: {
        name: name.trim(),
        description: description.trim(),
        amenities: amenities
          .split(",")
          .map((a) => a.trim())
          .filter(Boolean),
        color,
        sort_index: item?.sort_index ?? setup.categories.length,
        // Emptied: beds of this category are no longer charged.
        charge_definition: mayPrice && amount === "" ? null : link || null,
        ...(changed ? { price: amount.trim() } : {}),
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
        <Input
          id={id}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
      )}
    </Labelled>
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {item ? t("Edit category") : t("Add category")}
          </DialogTitle>
        </DialogHeader>
        {text(t("Name"), name, setName)}
        {text(t("Description"), description, setDescription)}
        {text(
          t("What the patient gets"),
          amenities,
          setAmenities,
          t("Separate with commas, for example: AC, TV, Meals"),
        )}
        <Labelled
          text={t("Price for one day (₹)")}
          hint={
            !mayPrice
              ? t("Only someone who may change prices can edit this.")
              : amount === ""
                ? t("Empty means this bed is not charged.")
                : !item?.taxed && Number(amount) > 5000
                  ? t(
                      "Rooms above ₹5,000 a day, except ICU, usually need 5% GST. Set it in Accounts, GST. Bills already made do not change.",
                    )
                  : item?.taxed
                    ? t(
                        "Before tax. Charged automatically for each day. Bills already made do not change.",
                      )
                    : t(
                        "Charged automatically for each day. Bills already made do not change.",
                      )
          }
        >
          {(id) => (
            <Input
              id={id}
              inputMode="decimal"
              value={amount}
              disabled={!mayPrice}
              aria-invalid={wrong}
              onChange={(event) =>
                setAmount(event.target.value.replaceAll(",", ""))
              }
            />
          )}
        </Labelled>
        <details className="text-sm">
          <summary className="cursor-pointer text-muted-foreground">
            {t("Use an item that is already in the rate list")}
          </summary>
          <div className="mt-2">
            <Choice
              label={t("Item in the rate list")}
              value={link}
              onChange={(id) => {
                setLink(id);
                setAmount(priceOf(id));
              }}
              none={t("Its own price")}
              options={Object.fromEntries(
                setup.prices.map((p) => [
                  p.id,
                  `${p.title}${p.price ? ` (${money(p.price)})` : ""}`,
                ]),
              )}
            />
          </div>
        </details>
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
          <Button
            disabled={!name.trim() || wrong || save.isPending}
            onClick={() => save.mutate()}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
