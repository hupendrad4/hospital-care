import { useDeferredValue, useState } from "react";

import { ErrorState, Loading } from "@/components/Common";
import { Input } from "@/components/ui/input";
import { bedsPath } from "@/lib/api";
import { useApi, useBeds, useT } from "@/lib/beds";
import type { Inpatient } from "@/types";

/** Patients now in the hospital, those still waiting for a bed first. */
export function PatientChoice({
  value,
  onChange,
}: {
  value: string;
  onChange: (encounter: string, gender: string) => void;
}) {
  const t = useT();
  const { facilityId } = useBeds();
  const [text, setText] = useState("");
  const search = useDeferredValue(text.trim());
  const patients = useApi<{ results: Inpatient[] }>(
    bedsPath(facilityId, `patients/?${new URLSearchParams({ search })}`),
  );
  const rows = [...(patients.data?.results ?? [])].sort(
    (a, b) => Number(Boolean(a.bed)) - Number(Boolean(b.bed)),
  );
  return (
    <div className="flex flex-col gap-2">
      <Input
        type="search"
        aria-label={t("Search patient by name")}
        placeholder={t("Search patient by name")}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      {patients.error ? (
        <ErrorState error={patients.error} />
      ) : !patients.data ? (
        <Loading />
      ) : rows.length === 0 ? (
        <p className="p-3 text-sm text-muted-foreground">
          {t("No admitted patient found. Register and admit the patient first.")}
        </p>
      ) : (
        <div
          role="radiogroup"
          aria-label={t("Patient")}
          className="max-h-60 divide-y overflow-y-auto rounded-md border"
        >
          {rows.map((row) => (
            <label
              key={row.id}
              className="flex cursor-pointer items-center gap-3 px-3 py-2 text-sm hover:bg-muted-background has-checked:bg-muted"
            >
              <input
                type="radio"
                name="bed-patient"
                checked={value === row.id}
                onChange={() => onChange(row.id, row.patient.gender)}
              />
              <span className="min-w-0 grow">
                <span className="block font-medium">{row.patient.name}</span>
                <span className="text-muted-foreground">
                  {[row.patient.gender.replaceAll("_", " "), row.patient.year_of_birth]
                    .filter(Boolean)
                    .join(", ")}
                </span>
              </span>
              <span className="shrink-0 text-muted-foreground">
                {row.bed ? `${t("Now in")} ${row.bed}` : t("Waiting for a bed")}
              </span>
            </label>
          ))}
        </div>
      )}
    </div>
  );
}
