import { useState } from "react";
import { toast } from "sonner";

import { Panel, Tile, Tiles } from "@/components/Charts";
import { ErrorState, Labelled, Loading } from "@/components/Common";
import { Badge } from "@/components/ui/badge";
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { reportsPath } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useApi, useReports, useT, useWrite } from "@/lib/reports";
import type { Stock, StockItem } from "@/types";

export function StockReport() {
  const t = useT();
  const { facilityId, config } = useReports();
  const stock = useApi<Stock>(reportsPath(facilityId, "stock/"));
  const [text, setText] = useState("");
  const [all, setAll] = useState(false);
  const [editing, setEditing] = useState<StockItem | null>(null);
  if (stock.error)
    return (
      <ErrorState error={stock.error} retry={() => void stock.refetch()} />
    );
  if (!stock.data) return <Loading />;
  const { items, expiring } = stock.data;
  const count = (state: StockItem["state"]) =>
    items.filter((item) => item.state === state).length;
  const expired = expiring.filter((batch) => batch.expired).length;
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = items.filter(
    (item) =>
      // Searching looks through everything, so nothing seems to be missing.
      (all || words.length > 0 || item.state !== "enough") &&
      words.every((word) =>
        `${item.name} ${item.location.name}`.toLowerCase().includes(word),
      ),
  );
  return (
    <>
      <Tiles>
        <Tile label={t("Finished")} value={count("none")} />
        <Tile label={t("Running low")} value={count("low")} />
        <Tile label={t("Expired")} value={expired} note={t("Remove from the shelf")} />
        <Tile
          label={t("Expiring soon")}
          value={expiring.length - expired}
          note={t("in the next 90 days")}
        />
      </Tiles>
      <Panel
        title={t("Items to order")}
        hint={t("Expired stock is not counted. Set a low level so the item shows here in time.")}
      >
        <div className="mb-3 flex flex-wrap gap-2">
          <Input
            type="search"
            className="max-w-sm"
            aria-label={t("Search item or store")}
            placeholder={t("Search item or store")}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <Button
            variant="outline"
            aria-pressed={all}
            onClick={() => setAll(!all)}
          >
            {all ? t("Show only items to order") : t("Show all items")}
          </Button>
        </div>
        {shown.length === 0 ? (
          <p className="py-4 text-sm text-muted-foreground">
            {words.length ? t("No item matches.") : t("Nothing needs ordering now.")}
          </p>
        ) : (
          <div className="max-h-96 overflow-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("Item")}</TableHead>
                  <TableHead>{t("Store")}</TableHead>
                  <TableHead className="text-end">{t("Left")}</TableHead>
                  <TableHead className="text-end">{t("Low level")}</TableHead>
                  <TableHead>{t("Status")}</TableHead>
                  <TableHead>
                    <span className="sr-only">{t("Actions")}</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {shown.map((item) => (
                  <TableRow key={item.product + item.location.id}>
                    <TableCell className="whitespace-normal">{item.name}</TableCell>
                    <TableCell>{item.location.name}</TableCell>
                    <TableCell className="text-end tabular-nums">
                      {item.quantity}
                    </TableCell>
                    <TableCell className="text-end tabular-nums">
                      {item.minimum ?? "–"}
                    </TableCell>
                    <TableCell>
                      {item.state === "none" ? (
                        <Badge variant="destructive">{t("Finished")}</Badge>
                      ) : item.state === "low" ? (
                        <Badge variant="warning">{t("Running low")}</Badge>
                      ) : (
                        <Badge variant="success">{t("Enough")}</Badge>
                      )}
                    </TableCell>
                    <TableCell className="text-end">
                      {config.permissions.set_level && (
                        <Button
                          size="sm"
                          variant="outline"
                          aria-label={`${t("Set low level")}: ${item.name}, ${item.location.name}`}
                          onClick={() => setEditing(item)}
                        >
                          {t("Set low level")}
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </Panel>
      <Panel title={t("Expired and expiring soon")}>
        {expiring.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            {t("Nothing expires in the next 90 days.")}
          </p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("Item")}</TableHead>
                <TableHead>{t("Lot number")}</TableHead>
                <TableHead>{t("Store")}</TableHead>
                <TableHead className="text-end">{t("Left")}</TableHead>
                <TableHead>{t("Expires")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {expiring.map((batch) => (
                <TableRow key={batch.name + batch.lot_number + batch.location}>
                  <TableCell className="whitespace-normal">{batch.name}</TableCell>
                  <TableCell className="font-mono">{batch.lot_number}</TableCell>
                  <TableCell>{batch.location}</TableCell>
                  <TableCell className="text-end tabular-nums">
                    {batch.quantity}
                  </TableCell>
                  <TableCell>
                    {formatDate(`${batch.expiry_date}T00:00`)}{" "}
                    {batch.expired && (
                      <Badge variant="destructive">{t("Expired")}</Badge>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Panel>
      {editing && <LevelDialog item={editing} onClose={() => setEditing(null)} />}
    </>
  );
}

function LevelDialog({ item, onClose }: { item: StockItem; onClose: () => void }) {
  const t = useT();
  const [value, setValue] = useState(item.minimum ?? "");
  const save = useWrite<void>(
    () => ({
      path: "stock/level/",
      body: {
        product: item.product,
        location: item.location.id,
        minimum: value === "" ? null : value,
      },
    }),
    () => {
      toast.success(t("Low level saved"));
      onClose();
    },
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("Set low level")}</DialogTitle>
          <DialogDescription>
            {item.name} · {item.location.name}
          </DialogDescription>
        </DialogHeader>
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          <Labelled
            text={t("Show as low when this many are left")}
            hint={t("Leave empty for no low level.")}
          >
            {(id) => (
              <Input
                id={id}
                type="number"
                min={0}
                step={0.001}
                value={value}
                onChange={(event) => setValue(event.target.value)}
              />
            )}
          </Labelled>
          <DialogFooter>
            <Button type="submit" disabled={save.isPending}>
              {t("Save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
