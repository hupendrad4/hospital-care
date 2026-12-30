import { useState } from "react";

import { Choice, Labelled, Section } from "@/components/Common";
import { StockChoice } from "@/components/StockChoice";
import { ReasonDialog } from "@/components/ReasonDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatDate, money } from "@/lib/format";
import { useT, useTheatre, useWrite } from "@/lib/theatre";
import { cn } from "@/lib/utils";
import type { Item, StockRow, SurgeryCase } from "@/types";

const BLANK = {
  kind: "consumable",
  name: "",
  manufacturer: "",
  lot_number: "",
  serial_number: "",
  expiry_date: "",
  quantity: "1",
};

export function Items({ item }: { item: SurgeryCase }) {
  const t = useT();
  const { config } = useTheatre();
  const [form, setForm] = useState<typeof BLANK | null>(null);
  const [fromStock, setFromStock] = useState(true);
  const [stock, setStock] = useState<StockRow | null>(null);
  const open = () => {
    setForm(BLANK);
    setStock(null);
    setFromStock(true);
  };
  const canWrite =
    config.permissions.progress_case &&
    ["anaesthesia", "in_progress", "completed"].includes(item.status);
  const add = useWrite<typeof BLANK>(
    (body) => ({
      path: `cases/${item.id}/items/`,
      body: fromStock
        ? {
            kind: body.kind,
            stock: stock?.id,
            serial_number: body.serial_number,
            quantity: body.quantity,
          }
        : { ...body, expiry_date: body.expiry_date || null },
    }),
    () => setForm(null),
  );
  const remove = useWrite<{ row: Item; reason: string }>(({ row, reason }) => ({
    path: `cases/${item.id}/items/${row.id}/void/`,
    body: { reason },
  }));
  const text = (
    key: keyof typeof BLANK,
    title: string,
    props: React.ComponentProps<typeof Input> = {},
  ) =>
    form && (
      <Labelled text={title}>
        {(id) => (
          <Input
            id={id}
            value={form[key]}
            onChange={(e) => setForm({ ...form, [key]: e.target.value })}
            {...props}
          />
        )}
      </Labelled>
    );
  const untraced =
    form?.kind === "implant" &&
    !(fromStock ? !stock || stock.lot_number : form.lot_number.trim()) &&
    !form.serial_number.trim();
  const tooMany =
    fromStock && stock !== null && Number(form?.quantity) > Number(stock.available);
  const ready = !untraced && !tooMany && (!fromStock || stock);
  return (
    <Section
      title={t("Implants and consumables")}
      actions={
        canWrite &&
        !form && (
          <Button variant="outline" onClick={open}>
            {t("Record item")}
          </Button>
        )
      }
    >
      {item.items.length ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("Item")}</TableHead>
              <TableHead>{t("Lot / serial")}</TableHead>
              <TableHead>{t("Expiry")}</TableHead>
              <TableHead className="text-end">{t("Quantity")}</TableHead>
              <TableHead>
                <span className="sr-only">{t("Actions")}</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {item.items.map((row) => (
              <TableRow key={row.id}>
                <TableCell>
                  <span
                    className={cn(
                      row.voided_at && "text-muted-foreground line-through",
                    )}
                  >
                    {row.name}
                  </span>{" "}
                  <Badge variant="neutral">
                    {row.kind === "implant" ? t("Implant") : t("Consumable")}
                  </Badge>
                  {row.manufacturer && (
                    <span className="block text-muted-foreground">
                      {row.manufacturer}
                    </span>
                  )}
                  {row.stock_location && !row.voided_at && (
                    <span className="block text-muted-foreground">
                      {t("From stock")}: {row.stock_location}
                      {row.price && ` · ${money(row.price)}`}
                    </span>
                  )}
                  {row.voided_at && (
                    <span className="block">
                      {t("Removed")}: {row.void_reason}
                    </span>
                  )}
                </TableCell>
                <TableCell className="font-mono">
                  {[row.lot_number, row.serial_number]
                    .filter(Boolean)
                    .join(" / ")}
                </TableCell>
                <TableCell>
                  {row.expiry_date && formatDate(`${row.expiry_date}T00:00`)}{" "}
                  {row.expired_when_used && (
                    <Badge variant="destructive">{t("Expired when used")}</Badge>
                  )}
                </TableCell>
                <TableCell className="text-end tabular-nums">
                  {Number(row.quantity)}
                </TableCell>
                <TableCell>
                  {canWrite && !row.voided_at && (
                    <ReasonDialog
                      action={t("Remove item")}
                      destructive
                      size="sm"
                      pending={remove.isPending}
                      onConfirm={(reason) => remove.mutate({ row, reason })}
                    />
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : (
        <p className="text-sm text-muted-foreground">{t("Nothing recorded")}</p>
      )}
      {form && (
        <form
          className="flex max-w-xl flex-col gap-4 rounded-md border p-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (ready) add.mutate(form);
          }}
        >
          <div role="group" aria-label={t("Where the item came from")} className="flex flex-wrap gap-2">
            {[true, false].map((choice) => (
              <Button
                key={String(choice)}
                type="button"
                variant={fromStock === choice ? "default" : "outline"}
                aria-pressed={fromStock === choice}
                onClick={() => setFromStock(choice)}
              >
                {choice ? t("From hospital stock") : t("Not in stock")}
              </Button>
            ))}
          </div>
          <Labelled text={t("Type")}>
            {(id) => (
              <Choice
                id={id}
                value={form.kind}
                onChange={(kind) => setForm({ ...form, kind })}
                options={{
                  consumable: t("Consumable"),
                  implant: t("Implant"),
                }}
              />
            )}
          </Labelled>
          {fromStock ? (
            <StockChoice value={stock} onChange={setStock} />
          ) : (
            <>
              {text("name", t("Name"), { required: true, maxLength: 255 })}
              {text("manufacturer", t("Manufacturer"), { maxLength: 255 })}
              {text("lot_number", t("Lot number"), { maxLength: 100 })}
            </>
          )}
          {text("serial_number", t("Serial number"), { maxLength: 100 })}
          {untraced && (
            <p className="text-sm">
              {t("An implant needs a lot number or a serial number.")}
            </p>
          )}
          {!fromStock && text("expiry_date", t("Expiry date"), { type: "date" })}
          {text("quantity", t("Quantity"), {
            type: "number",
            min: 0.001,
            step: 0.001,
            required: true,
          })}
          {tooMany && (
            <p role="alert" className="text-sm text-destructive">
              {t("Only {{count}} left in stock.", { count: Number(stock.available) })}
            </p>
          )}
          {fromStock && stock?.has_price && (
            <p className="text-sm text-muted-foreground">
              {t("This item is added to the patient's bill, separately from the surgery charge.")}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={!ready || add.isPending}>
              {t("Save item")}
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => setForm(null)}
            >
              {t("Discard changes")}
            </Button>
          </div>
        </form>
      )}
    </Section>
  );
}
