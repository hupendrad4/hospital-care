import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";

import { BookingDialog } from "@/components/BookingDialog";
import { Charge } from "@/components/Charge";
import { Checklists } from "@/components/Checklist";
import {
  ErrorState,
  linkButton,
  Loading,
  PageShell,
  Section,
  StatusBadge,
} from "@/components/Common";
import { Items } from "@/components/Items";
import { NoteSection } from "@/components/Notes";
import { ReasonDialog } from "@/components/ReasonDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ApiError, theatrePath } from "@/lib/api";
import { formatDateTime, formatTime, userName } from "@/lib/format";
import {
  EVENT,
  LATERALITY,
  NEXT,
  PRIORITY,
  STATUS,
  TEAM_ROLE,
} from "@/lib/labels";
import { useApi, useT, useTheatre, useWrite } from "@/lib/theatre";
import type { CaseStatus, SurgeryCase } from "@/types";

export function CasePage({ caseId }: { caseId: string }) {
  const t = useT();
  const { facilityId } = useTheatre();
  const query = useApi<SurgeryCase>(
    theatrePath(facilityId, `cases/${caseId}/`),
    { refetchInterval: 60_000 },
  );
  if (query.error && !query.data)
    return (
      <ErrorState
        error={
          query.error instanceof ApiError && query.error.status === 403
            ? new Error(
                t("Opening a case needs access to the patient's encounter, or a role on the case."),
              )
            : query.error
        }
        retry={() => void query.refetch()}
      />
    );
  if (!query.data) return <Loading />;
  return <CaseDetail item={query.data} />;
}

function CaseDetail({ item }: { item: SurgeryCase }) {
  const t = useT();
  const { facilityId, config } = useTheatre();
  const home = `/facility/${facilityId}/theatre`;
  const open = !["completed", "cancelled"].includes(item.status);
  return (
    <PageShell
      title={item.patient.name}
      back={{ to: home, text: t("Theatre schedule") }}
      actions={
        config.permissions.write_case &&
        open && (
          <>
            <Link
              to={`${home}/cases/${item.id}/edit`}
              className={linkButton({ variant: "outline" })}
            >
              {t("Edit surgery")}
            </Link>
            {["requested", "scheduled"].includes(item.status) && (
              <BookingDialog
                key={`${item.room?.id}-${item.scheduled_start}-${item.scheduled_end}`}
                item={item}
              />
            )}
          </>
        )
      }
    >
      <Summary item={item} />
      <Progress item={item} />
      <Checklists item={item} />
      <NoteSection item={item} kind="anaesthesia" />
      <NoteSection item={item} kind="operation" />
      <Items item={item} />
      <Charge item={item} />
      <History item={item} />
    </PageShell>
  );
}

function Summary({ item }: { item: SurgeryCase }) {
  const t = useT();
  const { facilityId } = useTheatre();
  const time = (value: string | null) =>
    value ? formatDateTime(value) : t("Not recorded");
  const rows: [string, ReactNode][] = [
    [t("Side"), t(LATERALITY[item.laterality])],
    [t("Priority"), t(PRIORITY[item.priority])],
    [t("Reason for surgery"), item.indication || t("Not recorded")],
    [t("Surgeon"), userName(item.surgeon)],
    [t("Anaesthetist"), userName(item.anaesthetist) || t("Not assigned")],
    ...item.team.map(({ role, user }): [string, ReactNode] => [
      t(TEAM_ROLE[role]),
      userName(user),
    ]),
    [t("Theatre"), item.room?.location.name ?? t("Not booked")],
    [
      t("Planned time"),
      item.scheduled_start && item.scheduled_end
        ? `${formatDateTime(item.scheduled_start)} – ${formatTime(item.scheduled_end)}`
        : t("Not booked"),
    ],
    [t("Anaesthesia started"), time(item.anaesthesia_start)],
    [t("Operation started"), time(item.actual_start)],
    [t("Operation ended"), time(item.actual_end)],
  ];
  return (
    <Section
      title={item.procedure_name}
      actions={
        <Link
          to={`/facility/${facilityId}/patient/${item.patient.id}/encounter/${item.encounter}/updates`}
          className={linkButton({ variant: "outline", size: "sm" })}
        >
          {t("Open encounter")}
        </Link>
      }
    >
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <StatusBadge status={item.status} />
        {item.priority !== "elective" && (
          <Badge variant={item.priority === "emergency" ? "destructive" : "orange"}>
            {t(PRIORITY[item.priority])}
          </Badge>
        )}
        <span>
          {[
            item.patient.gender.replaceAll("_", " "),
            item.patient.year_of_birth &&
              `${t("Born")} ${item.patient.year_of_birth}`,
          ]
            .filter(Boolean)
            .join(" · ")}
        </span>
      </div>
      <dl className="grid gap-3 rounded-md border p-4 text-sm @3xl:grid-cols-3">
        {rows.map(([name, value], index) => (
          <div key={index}>
            <dt className="text-muted-foreground">{name}</dt>
            <dd className="font-medium whitespace-pre-wrap">{value}</dd>
          </div>
        ))}
      </dl>
    </Section>
  );
}

function Progress({ item }: { item: SurgeryCase }) {
  const t = useT();
  const { config } = useTheatre();
  const move = useWrite<{ status: CaseStatus; reason?: string }>((body) => ({
    path: `cases/${item.id}/transition/`,
    body,
  }));
  if (!config.permissions.progress_case) return null;
  const next = NEXT[item.status];
  const signed =
    next && item.signoffs.some((s) => s.stage === next.stage && !s.voided_at);
  const signedNote = (kind: string) =>
    item.notes.some((note) => note.kind === kind && note.signed_at);
  const missingNotes =
    next?.to === "completed"
      ? [
          !signedNote("operation") && t("Operation note"),
          item.anaesthetist && !signedNote("anaesthesia") && t("Anaesthesia note"),
        ].filter(Boolean)
      : [];
  const cancellable = ["requested", "scheduled", "ready", "anaesthesia"].includes(
    item.status,
  );
  if (!next && !cancellable) return null;
  return (
    <Section title={t("Next step")}>
      {next && !signed && (
        <p className="text-sm">
          {t("Sign this checklist first")}:{" "}
          <span className="font-semibold">
            {t(config.checklists.stages[next.stage].title)}
          </span>
        </p>
      )}
      {missingNotes.length > 0 && (
        <p className="text-sm">
          {t("Write and sign before completing")}:{" "}
          <span className="font-semibold">{missingNotes.join(", ")}</span>
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {next && (
          <Button
            disabled={!signed || missingNotes.length > 0 || move.isPending}
            onClick={() => move.mutate({ status: next.to })}
          >
            {t(next.action)}
          </Button>
        )}
        {item.status === "scheduled" && (
          <ReasonDialog
            action={t("Release booking")}
            pending={move.isPending}
            onConfirm={(reason) => move.mutate({ status: "requested", reason })}
          />
        )}
        {item.status === "ready" && (
          <ReasonDialog
            action={t("Return to scheduled")}
            pending={move.isPending}
            onConfirm={(reason) => move.mutate({ status: "scheduled", reason })}
          />
        )}
        {cancellable && (
          <ReasonDialog
            action={t("Cancel surgery")}
            destructive
            pending={move.isPending}
            onConfirm={(reason) => move.mutate({ status: "cancelled", reason })}
          />
        )}
      </div>
    </Section>
  );
}

function History({ item }: { item: SurgeryCase }) {
  const t = useT();
  return (
    <Section title={t("History")}>
      <ol className="divide-y rounded-md border text-sm">
        {[...item.events].reverse().map((event) => (
          <li key={event.id} className="px-4 py-2">
            <span className="font-medium">
              {t(EVENT[event.action] ?? event.action)}
            </span>
            {event.from_status !== event.to_status &&
              `: ${t(STATUS[event.to_status].text)}`}
            {event.reason && ` (${event.reason})`}
            <span className="block text-muted-foreground">
              {userName(event.created_by)}, {formatDateTime(event.created_date)}
            </span>
          </li>
        ))}
      </ol>
    </Section>
  );
}
