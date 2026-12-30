import { Link } from "@tanstack/react-router";
import { AlertCircle, ChevronLeft, ChevronRight } from "lucide-react";
import { useId, type ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button, buttonVariants } from "@/components/ui/button";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Spinner } from "@/components/ui/spinner";
import { useT } from "@/lib/payroll";
import { monthName, shiftMonth } from "@/lib/pay";
import { cn } from "@/lib/utils";

/** Button styling for a link. The variants only look right once merged. */
export const linkButton = (options?: Parameters<typeof buttonVariants>[0]) =>
  cn(buttonVariants(options));

export function Loading() {
  const t = useT();
  return (
    <div
      role="status"
      className="flex items-center justify-center gap-2 p-8 text-sm text-muted-foreground"
    >
      <Spinner />
      {t("Loading…")}
    </div>
  );
}

export function ErrorState({
  error,
  retry,
}: {
  error: Error;
  retry?: () => void;
}) {
  const t = useT();
  return (
    <Alert variant="destructive" className="my-4">
      <AlertCircle />
      <AlertTitle>{t("Could not load this information")}</AlertTitle>
      <AlertDescription>
        <p>{error.message}</p>
        {retry && (
          <Button variant="outline" size="sm" onClick={retry}>
            {t("Try again")}
          </Button>
        )}
      </AlertDescription>
    </Alert>
  );
}

export function PageShell({
  title,
  back,
  actions,
  children,
}: {
  title: string;
  back?: { to: string; text: string };
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="@container py-4">
      {back && (
        <Link to={back.to} className={cn(linkButton({ variant: "link", size: "sm" }), "px-0")}>
          {back.text}
        </Link>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl leading-tight font-bold">{title}</h1>
        <div className="flex flex-wrap gap-2">{actions}</div>
      </div>
      <div className="my-4 flex flex-col gap-4">{children}</div>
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
  const id = useId();
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id={id} className="text-lg font-semibold">
          {title}
        </h2>
        {actions}
      </div>
      {children}
    </section>
  );
}

export function Labelled({
  text,
  hint,
  children,
}: {
  text: string;
  hint?: string;
  children: (id: string) => ReactNode;
}) {
  const id = useId();
  return (
    <Field>
      <FieldLabel htmlFor={id}>{text}</FieldLabel>
      {children(id)}
      {hint && <FieldDescription>{hint}</FieldDescription>}
    </Field>
  );
}

// The select component reserves the empty string for "nothing chosen yet".
const NONE = "__none__";

export function Choice({
  id,
  value,
  onChange,
  options,
  none,
  disabled,
  label,
}: {
  id?: string;
  value: string;
  onChange: (value: string) => void;
  options: Record<string, string>;
  /** Text for an explicit empty choice, for optional fields. */
  none?: string;
  disabled?: boolean;
  label?: string;
}) {
  const t = useT();
  const items = { ...(none ? { [NONE]: none } : {}), ...options };
  return (
    <Select
      value={value || (none ? NONE : null)}
      onValueChange={(next) => onChange(!next || next === NONE ? "" : String(next))}
      disabled={disabled}
      items={items}
    >
      <SelectTrigger id={id} aria-label={label} className="w-full">
        <SelectValue placeholder={t("Choose")} />
      </SelectTrigger>
      <SelectContent>
        {Object.entries(items).map(([key, text]) => (
          <SelectItem key={key} value={key}>
            {text}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

export function Quiet({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-lg border p-6 text-center text-sm text-muted-foreground">
      {children}
    </p>
  );
}

export function MonthPicker({
  month,
  onChange,
}: {
  month: string;
  onChange: (month: string) => void;
}) {
  const t = useT();
  return (
    <div className="flex items-center gap-2">
      <Button
        variant="outline"
        size="sm"
        aria-label={t("Month before")}
        onClick={() => onChange(shiftMonth(month, -1))}
      >
        <ChevronLeft />
      </Button>
      <span aria-live="polite" className="min-w-36 text-center font-medium">
        {monthName(month)}
      </span>
      <Button
        variant="outline"
        size="sm"
        aria-label={t("Next month")}
        onClick={() => onChange(shiftMonth(month, 1))}
      >
        <ChevronRight />
      </Button>
    </div>
  );
}

export function Tick({
  text,
  checked,
  onChange,
}: {
  text: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <input
        type="checkbox"
        className="size-4 accent-primary-700"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      {text}
    </label>
  );
}
