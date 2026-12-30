import { CircleCheck, TriangleAlert } from "lucide-react";

import { useT } from "@/lib/ambulance";
import { allGood, PAPER } from "@/lib/trips";
import type { Paper, Papers } from "@/types";

/** Says in words what has run out, what soon will, and what was never entered. */
export function PaperNotes({ papers }: { papers: Papers }) {
  const t = useT();
  const list = (items: Paper[]) => items.map((item) => t(PAPER[item])).join(", ");
  if (allGood(papers))
    return (
      <span className="flex items-center gap-1">
        <CircleCheck aria-hidden className="size-4 shrink-0" />
        {t("Certificates and service in date")}
      </span>
    );
  return (
    <span className="flex flex-col gap-0.5">
      {papers.expired.length > 0 && (
        <b className="flex items-start gap-1 text-red-700 dark:text-red-300">
          <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
          {t("Out of date: {{list}}", { list: list(papers.expired) })}
        </b>
      )}
      {papers.soon.length > 0 && (
        <span className="flex items-start gap-1 text-amber-800 dark:text-amber-200">
          <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
          {t("Runs out soon: {{list}}", { list: list(papers.soon) })}
        </span>
      )}
      {papers.missing.length > 0 && (
        <span>{t("No date entered: {{list}}", { list: list(papers.missing) })}</span>
      )}
    </span>
  );
}
