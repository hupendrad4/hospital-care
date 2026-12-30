import { useDeferredValue, useState } from "react";

import { ErrorState } from "@/components/Common";
import { Input } from "@/components/ui/input";
import { useAmbulance, useApi, useT } from "@/lib/ambulance";
import { ambulancePath } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { Visit } from "@/types";

/** Finds a visit to this hospital by the patient's name or phone number. */
export function VisitChoice({
  value,
  onChange,
}: {
  value: string;
  onChange: (visit: string) => void;
}) {
  const t = useT();
  const { facilityId } = useAmbulance();
  const [text, setText] = useState("");
  const search = useDeferredValue(text.trim());
  const ready = search.length >= 3;
  const visits = useApi<{ results: Visit[] }>(
    ambulancePath(facilityId, `visits/?${new URLSearchParams({ search })}`),
    { enabled: ready },
  );
  const rows = visits.data?.results ?? [];
  return (
    <div className="flex flex-col gap-2">
      <Input
        type="search"
        aria-label={t("Patient's name or phone number")}
        placeholder={t("Patient's name or phone number")}
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          onChange("");
        }}
      />
      {visits.error && <ErrorState error={visits.error} />}
      {ready && visits.data && !rows.length && (
        <p className="text-sm text-muted-foreground">
          {t("No visit found. The patient must be registered at this hospital first.")}
        </p>
      )}
      {ready && rows.length > 0 && (
        <div
          role="radiogroup"
          aria-label={t("Visit")}
          className="max-h-48 divide-y overflow-y-auto rounded-md border"
        >
          {rows.map((row) => (
            <label
              key={row.id}
              className="flex cursor-pointer items-center gap-3 px-3 py-2 text-sm hover:bg-muted-background has-checked:bg-muted"
            >
              <input
                type="radio"
                name="ambulance-visit"
                checked={value === row.id}
                onChange={() => onChange(row.id)}
              />
              <span>
                <span className="block font-medium">{row.name}</span>
                <span className="text-muted-foreground">
                  {[row.gender?.replaceAll("_", " "), row.year_of_birth]
                    .filter(Boolean)
                    .join(", ")}
                  {" · "}
                  {t("Visit from {{date}}", { date: formatDate(row.date) })}
                  {", "}
                  {row.status.replaceAll("_", " ")}
                </span>
              </span>
            </label>
          ))}
        </div>
      )}
    </div>
  );
}
