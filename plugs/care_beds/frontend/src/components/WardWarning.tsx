import { TriangleAlert } from "lucide-react";

import { useT } from "@/lib/beds";
import { isWrongWard } from "@/lib/board";

/** Points out a man in a women's ward or the reverse. Staff may still go on. */
export function WardWarning({
  ward,
  gender,
}: {
  ward?: string | null;
  gender?: string | null;
}) {
  const t = useT();
  if (!isWrongWard(ward, gender)) return null;
  return (
    <p
      role="alert"
      className="flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm font-medium text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-50"
    >
      <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
      {gender === "male"
        ? t("This patient is a man, but {{ward}} is for women. Check before you go on.", { ward })
        : t("This patient is a woman, but {{ward}} is for men. Check before you go on.", { ward })}
    </p>
  );
}
