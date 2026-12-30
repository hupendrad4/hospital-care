import { ErrorState, Loading, Section } from "@/components/Common";
import { Nothing } from "@/components/Form";
import { IssueCard } from "@/components/IssueCard";
import { bloodbankPath } from "@/lib/api";
import { useApi, useBloodbank, useT } from "@/lib/bloodbank";
import type { Issue } from "@/types";

/** Bags that are out, those that need someone first. */
export function GivenOut() {
  const t = useT();
  const { facilityId } = useBloodbank();
  const list = useApi<{ results: Issue[] }>(bloodbankPath(facilityId, "issues/"), {
    refetchInterval: 30_000,
  });
  if (list.error)
    return <ErrorState error={list.error} retry={() => void list.refetch()} />;
  if (!list.data) return <Loading />;
  const urgent = (issue: Issue) =>
    issue.problems.length > 0 || issue.needs_match || Boolean(issue.charge_problem);
  const rows = list.data.results;
  const groups = [
    { title: t("Needs attention now"), rows: rows.filter(urgent) },
    { title: t("Still out"), rows: rows.filter((i) => !urgent(i) && !i.ended_at && !i.returned_at) },
    { title: t("Used or returned in the last 7 days"), rows: rows.filter((i) => !urgent(i) && (i.ended_at || i.returned_at)) },
  ].filter((group) => group.rows.length);
  if (!groups.length)
    return <Nothing>{t("No bags are out, and none were given out in the last 7 days.")}</Nothing>;
  return groups.map((group) => (
    <Section key={group.title} title={group.title}>
      <ul className="flex flex-col gap-3">
        {group.rows.map((issue) => (
          <IssueCard key={issue.id} issue={issue} />
        ))}
      </ul>
    </Section>
  ));
}
