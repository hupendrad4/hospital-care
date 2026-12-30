import { Link } from "@tanstack/react-router";
import { AlertCircle, ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { Spinner } from "@/components/ui/spinner";
import type { AuditEvent, Status } from "../api/types";
import { useT } from "../context";
import { formatDateTime } from "../lib/dates";
import { label } from "../lib/labels";

const STATUS_COLORS: Record<Status, BadgeVariant> = {
  draft: "secondary",
  submitted: "blue",
  queried: "orange",
  approved: "green",
  partially_approved: "yellow",
  rejected: "destructive",
  cancelled: "secondary",
  partially_settled: "indigo",
  settled: "primary",
};

export function StatusBadge({ status }: { status: Status }) {
  const t = useT();
  return (
    <Badge variant={STATUS_COLORS[status]} size="sm">
      {t(label(status))}
    </Badge>
  );
}

export function Loading() {
  const t = useT();
  return (
    <div
      role="status"
      className="flex items-center gap-2 py-6 text-sm text-muted-foreground"
    >
      <Spinner />
      {t("Loading")}
    </div>
  );
}

export function LoadError({
  error,
  retry,
}: {
  error: Error;
  retry: () => void;
}) {
  const t = useT();
  return (
    <Alert variant="destructive" className="my-4">
      <AlertCircle />
      <AlertTitle>{t("Could not load insurance records")}</AlertTitle>
      <AlertDescription>
        <p>{error.message}</p>
        <Button variant="outline" size="sm" onClick={retry}>
          {t("Try again")}
        </Button>
      </AlertDescription>
    </Alert>
  );
}

export function Nothing({ title, text }: { title: string; text: string }) {
  return (
    <Empty className="p-8">
      <EmptyHeader>
        <EmptyTitle>{title}</EmptyTitle>
        <EmptyDescription>{text}</EmptyDescription>
      </EmptyHeader>
    </Empty>
  );
}

/** A real link that looks like CARE's, to a path built at runtime. */
export function TextLink({
  to,
  children,
}: {
  to: string;
  children: ReactNode;
}) {
  return (
    <Link
      to={to}
      className="font-medium text-primary underline underline-offset-4 hover:text-primary-900"
    >
      {children}
    </Link>
  );
}

export function PageFrame({
  title,
  badge,
  actions,
  back,
  children,
}: {
  title: string;
  badge?: ReactNode;
  actions?: ReactNode;
  back?: { to: string; label: string };
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-4 py-4">
      {back && (
        <Button asChild variant="ghost" size="sm" className="w-fit">
          <Link to={back.to}>
            <ArrowLeft aria-hidden />
            {back.label}
          </Link>
        </Button>
      )}
      <header className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <h2 className="text-2xl leading-tight font-bold">{title}</h2>
          {badge}
        </div>
        <div className="flex flex-wrap gap-2">{actions}</div>
      </header>
      {children}
    </div>
  );
}

export function Section({
  title,
  actions,
  children,
}: {
  title: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-lg font-semibold">{title}</h3>
        <div className="flex flex-wrap gap-2">{actions}</div>
      </div>
      {children}
    </section>
  );
}

/** Label and value pairs in one bordered panel. */
export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid gap-4 rounded-lg border bg-card p-4 sm:grid-cols-2 lg:grid-cols-4">
      {items.map(([name, value]) => (
        <div key={name} className="min-w-0">
          <dt className="text-sm text-muted-foreground">{name}</dt>
          <dd className="text-base font-medium wrap-anywhere tabular-nums">
            {value ?? "-"}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function History({ events }: { events: AuditEvent[] }) {
  const t = useT();
  return (
    <Section title={t("History")}>
      <ol className="divide-y rounded-md border">
        {events.map((event) => (
          <li key={event.id} className="p-3 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{t(label(event.action))}</span>
              {event.to_status && event.to_status !== event.from_status && (
                <StatusBadge status={event.to_status} />
              )}
            </div>
            {event.note && <p className="wrap-anywhere">{event.note}</p>}
            <p className="text-muted-foreground">
              {[
                [event.created_by?.first_name, event.created_by?.last_name]
                  .filter(Boolean)
                  .join(" ") || event.created_by?.username,
                formatDateTime(event.created_date),
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </li>
        ))}
      </ol>
    </Section>
  );
}

export function ManualNote() {
  const t = useT();
  return (
    <p className="text-sm text-muted-foreground">
      {t(
        "This system does not contact insurers. Send requests through the payer's own portal or email, then record what happened here.",
      )}
    </p>
  );
}
