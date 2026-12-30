import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, PageShell, Section } from "@/components/Common";
import { Fact, Facts, GroupMark, Nothing, StatusBadge } from "@/components/Form";
import { GiveDialog } from "@/components/GiveDialog";
import { IssueCard } from "@/components/IssueCard";
import { MatchDialog, PatientBlood } from "@/components/PatientBlood";
import { ReasonDialog } from "@/components/ReasonDialog";
import { UnitLink } from "@/components/UnitList";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { bloodbankPath } from "@/lib/api";
import { choiceSteps, COMPONENTS, URGENCY } from "@/lib/blood";
import { useApi, useBloodbank, useT, useWrite } from "@/lib/bloodbank";
import { formatDateTime } from "@/lib/format";
import type { Choice, RequestPage as Data } from "@/types";

export function RequestPage({ requestId }: { requestId: string }) {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const [matching, setMatching] = useState<{ id: string; bag_number: string } | null>(null);
  const [giving, setGiving] = useState<{ choice: Choice; emergency: boolean } | null>(null);
  const [showAll, setShowAll] = useState(false);
  const page = useApi<Data>(bloodbankPath(facilityId, `requests/${requestId}/`), {
    refetchInterval: 30_000,
  });
  const step = useWrite(
    ({ step, ...body }: { step: string; unit?: string; reason?: string }) => ({
      path: `requests/${requestId}/${step}/`,
      body,
    }),
    () => toast.success(t("Saved")),
  );
  const back = { to: `/facility/${facilityId}/blood-bank`, text: t("Blood bank") };
  if (page.error)
    return (
      <PageShell title={t("Request for blood")} back={back}>
        <ErrorState error={page.error} retry={() => void page.refetch()} />
      </PageShell>
    );
  if (!page.data) return <Loading />;
  const row = page.data;
  const manage = config.permissions.manage;
  const open = row.status === "open";
  const urgency = URGENCY[row.urgency];
  const fits = (choice: Choice) => choice.kept || choiceSteps(choice).fits;
  const good = row.choices.filter(fits);
  const others = row.choices.filter((choice) => !fits(choice));
  const line = (choice: Choice) => (
    <ChoiceLine
      key={choice.id}
      choice={choice}
      pending={step.isPending}
      onMatch={() => setMatching(choice)}
      onKeep={() => step.mutate({ step: "reserve", unit: choice.id })}
      onStop={(reason) => step.mutate({ step: "unreserve", unit: choice.id, reason })}
      onGive={(emergency) => setGiving({ choice, emergency })}
      manage={manage && open}
    />
  );
  return (
    <PageShell
      title={`${t(COMPONENTS[row.component])} × ${row.units}`}
      back={back}
      actions={
        open &&
        manage && (
          <ReasonDialog
            action={t("Cancel request")}
            destructive
            pending={step.isPending}
            onConfirm={(reason) => step.mutate({ step: "cancel", reason })}
          />
        )
      }
    >
      <div className="flex flex-wrap gap-2">
        <Badge variant={urgency.variant}>{t(urgency.name)}</Badge>
        {!open && (
          <Badge variant="neutral">
            {row.status === "done" ? t("Complete") : t("Cancelled")}
          </Badge>
        )}
      </div>
      <Facts>
        <Fact name={t("Patient")}>
          {row.patient.name}
          <span className="block font-normal text-muted-foreground">
            {[row.patient.gender.replaceAll("_", " "), row.patient.year_of_birth, row.place]
              .filter(Boolean)
              .join(", ")}
          </span>
        </Fact>
        <Fact name={t("Needed by")}>{formatDateTime(row.needed_by)}</Fact>
        <Fact name={t("Why")}>{row.reason}</Fact>
        <Fact name={t("Doctor")}>{row.doctor}</Fact>
        <Fact name={t("Asked by")}>
          {row.requested_by}, {formatDateTime(row.requested_at)}
        </Fact>
        <Fact name={t("Patient or family agreed")}>
          {row.consent ? t("Yes") : row.consent_note}
        </Fact>
        <Fact name={t("Progress")}>
          {t("{{given}} of {{units}} given out, {{kept}} kept", {
            given: row.given,
            units: row.units,
            kept: row.kept,
          })}
        </Fact>
      </Facts>
      <PatientBlood blood={row.blood} encounter={row.encounter} closed={row.status === "cancelled"} />
      {row.issues.length > 0 && (
        <Section title={t("Given out for this request")}>
          <ul className="flex flex-col gap-3">
            {row.issues.map((issue) => (
              <IssueCard key={issue.id} issue={issue} onRequestPage onMatch={() => setMatching(issue.unit)} />
            ))}
          </ul>
        </Section>
      )}
      {open && (
        <Section title={t("Choose bags")}>
          <p className="text-sm text-muted-foreground">
            {t("Bags that expire first are at the top. First enter the cross-match, then keep the bag, then give it out.")}
          </p>
          {good.length ? (
            <ul className="divide-y rounded-lg border bg-card">{good.map(line)}</ul>
          ) : (
            <Nothing>
              {row.blood.state === "confirmed"
                ? t("No suitable bag is in stock.")
                : t("Bags can be chosen when the patient's blood group is confirmed.")}
            </Nothing>
          )}
          {others.length > 0 && (
            <>
              <Button variant="outline" size="sm" className="self-start" aria-expanded={showAll} onClick={() => setShowAll(!showAll)}>
                {showAll
                  ? t("Hide bags that do not fit")
                  : t("Show bags that do not fit: {{count}}", { count: others.length })}
              </Button>
              {showAll && <ul className="divide-y rounded-lg border bg-card">{others.map(line)}</ul>}
            </>
          )}
        </Section>
      )}
      <Link to={back.to} className="text-sm text-blue-700 underline underline-offset-4 dark:text-blue-300">
        {t("Back to the blood bank")}
      </Link>
      {matching && <MatchDialog unit={matching} blood={row.blood} onClose={() => setMatching(null)} />}
      {giving && <GiveDialog request={row} {...giving} onClose={() => setGiving(null)} />}
    </PageShell>
  );
}

function ChoiceLine({
  choice,
  manage,
  pending,
  onMatch,
  onKeep,
  onStop,
  onGive,
}: {
  choice: Choice;
  manage: boolean;
  pending: boolean;
  onMatch: () => void;
  onKeep: () => void;
  onStop: (reason: string) => void;
  onGive: (emergency: boolean) => void;
}) {
  const t = useT();
  const steps = choiceSteps(choice);
  return (
    <li className="flex flex-wrap items-center gap-3 p-3 text-sm">
      <GroupMark group={choice.group} />
      <span className="min-w-48 grow">
        <UnitLink id={choice.id}>{choice.bag_number}</UnitLink>
        <span className="block text-muted-foreground">
          {choice.volume_ml} ml · {t("Expires {{time}}", { time: formatDateTime(choice.expires_at) })}
        </span>
        {choice.matched_until && (
          <span className="block text-green-800 dark:text-green-300">
            {t("Cross-match good until {{time}}", { time: formatDateTime(choice.matched_until) })}
          </span>
        )}
        {choice.stops.map((stop) => (
          <span key={stop.code} className="block text-red-700 dark:text-red-300">
            {stop.text}
          </span>
        ))}
        {choice.warnings.map((warning) => (
          <span key={warning} className="block text-amber-800 dark:text-amber-300">
            {warning}
          </span>
        ))}
      </span>
      {choice.kept && <StatusBadge unit={choice} />}
      {manage && (
        <span className="flex flex-wrap gap-2">
          {steps.match && choice.needs_match && !choice.matched_until && (
            <Button size="sm" variant="outline" onClick={onMatch}>
              {t("Enter cross-match")}
            </Button>
          )}
          {!choice.needs_match && choice.component === "platelets" && (
            <Button size="sm" variant="ghost" onClick={onMatch}>
              {t("Enter cross-match")}
            </Button>
          )}
          {steps.keep && (
            <Button size="sm" variant="outline" disabled={pending} onClick={onKeep}>
              {t("Keep for this patient")}
            </Button>
          )}
          {steps.give && (
            <Button size="sm" onClick={() => onGive(false)}>
              {t("Give out")}
            </Button>
          )}
          {choice.kept && (
            <ReasonDialog action={t("Stop keeping")} size="sm" pending={pending} onConfirm={onStop} />
          )}
          {steps.emergency && (
            <Button size="sm" variant="destructive" onClick={() => onGive(true)}>
              {t("Emergency")}
            </Button>
          )}
        </span>
      )}
    </li>
  );
}
