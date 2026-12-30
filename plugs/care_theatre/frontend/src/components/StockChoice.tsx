import { useDeferredValue, useState } from "react";

import { Choice, ErrorState, Loading } from "@/components/Common";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { theatrePath } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useApi, useT, useTheatre } from "@/lib/theatre";
import type { Stock, StockRow } from "@/types";

/** What the hospital's stores hold now, soonest to expire first. */
export function StockChoice({
  value,
  onChange,
}: {
  value: StockRow | null;
  onChange: (row: StockRow) => void;
}) {
  const t = useT();
  const { facilityId } = useTheatre();
  const [text, setText] = useState("");
  const [location, setLocation] = useState("");
  const search = useDeferredValue(text.trim());
  const query = new URLSearchParams({ search, ...(location && { location }) });
  const stock = useApi<Stock>(theatrePath(facilityId, `stock/?${query}`));
  // Kept while a search is loading, so the box does not lose its options.
  const [locations, setLocations] = useState<Stock["locations"]>([]);
  if (stock.data && stock.data.locations.length !== locations.length)
    setLocations(stock.data.locations);
  return (
    <div className="flex flex-col gap-2">
      <Input
        type="search"
        aria-label={t("Search stock by name or lot number")}
        placeholder={t("Search stock by name or lot number")}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <Choice
        label={t("Store")}
        value={location}
        onChange={setLocation}
        none={t("All stores")}
        options={Object.fromEntries(locations.map((l) => [l.id, l.name]))}
      />
      {stock.error ? (
        <ErrorState error={stock.error} />
      ) : !stock.data ? (
        <Loading />
      ) : stock.data.results.length === 0 ? (
        <p className="p-3 text-sm text-muted-foreground">
          {t("Nothing in stock matches.")}
        </p>
      ) : (
        <div
          role="radiogroup"
          aria-label={t("Stock item")}
          className="max-h-60 divide-y overflow-y-auto rounded-md border"
        >
          {stock.data.results.map((row) => (
            <label
              key={row.id}
              className="flex cursor-pointer items-center gap-3 px-3 py-2 text-sm hover:bg-muted-background has-checked:bg-muted"
            >
              <input
                type="radio"
                name="theatre-stock"
                checked={value?.id === row.id}
                onChange={() => onChange(row)}
              />
              <span className="min-w-0 grow">
                <span className="block font-medium">{row.name}</span>
                <span className="text-muted-foreground">
                  {[
                    row.location,
                    row.lot_number && `${t("Lot")} ${row.lot_number}`,
                    row.expiry_date &&
                      `${t("Expires")} ${formatDate(`${row.expiry_date}T00:00`)}`,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>{" "}
                {row.expired && (
                  <Badge variant="destructive">{t("Expired")}</Badge>
                )}
              </span>
              <span className="shrink-0 tabular-nums">
                {Number(row.available)} {t("left")}
              </span>
            </label>
          ))}
        </div>
      )}
    </div>
  );
}
