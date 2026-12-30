import { TriangleAlert } from "lucide-react";

import { useT } from "@/lib/kitchen";
import { CHOICES } from "@/lib/meals";
import type { Plate } from "@/types";

/** What goes on a tray, the same on the screen, the printed list and the labels. */
export function PlateText({ plate }: { plate: Plate }) {
  const t = useT();
  return (
    <div className="flex min-w-0 flex-col gap-1 text-sm [overflow-wrap:anywhere]">
      <p>
        <b>{plate.diet || t("No diet order")}</b>
        {plate.choice && ` · ${t(CHOICES[plate.choice])}`}
      </p>
      {plate.allergies.length > 0 && (
        <p className="flex items-start gap-1 font-semibold text-red-800">
          <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
          {t("Food allergy: {{list}}", { list: plate.allergies.join(", ") })}
        </p>
      )}
      {plate.avoid && (
        <p className="font-semibold text-red-800">
          {t("Do not give: {{list}}", { list: plate.avoid })}
        </p>
      )}
      {plate.instructions && <p>{plate.instructions}</p>}
    </div>
  );
}
