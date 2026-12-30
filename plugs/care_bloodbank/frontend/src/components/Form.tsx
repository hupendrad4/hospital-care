import { AlertTriangle } from "lucide-react";
import { useId, type ReactNode } from "react";

import { Choice, Labelled } from "@/components/Common";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { GROUPS, showGroup, unitStatus } from "@/lib/blood";
import { useT } from "@/lib/bloodbank";
import type { Unit } from "@/types";

/** A window with a form. It stays open until the server has said yes. */
export function FormDialog({
  title,
  text,
  action,
  destructive,
  ready,
  pending,
  onSubmit,
  onClose,
  children,
}: {
  title: string;
  text?: string;
  action: string;
  destructive?: boolean;
  ready: boolean;
  pending: boolean;
  onSubmit: () => void;
  onClose: () => void;
  children: ReactNode;
}) {
  const t = useT();
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <form
          className="@container flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (ready && !pending) onSubmit();
          }}
        >
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            {text && <DialogDescription>{text}</DialogDescription>}
          </DialogHeader>
          {children}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("Go back")}
            </Button>
            <Button
              type="submit"
              variant={destructive ? "destructive-solid" : "default"}
              disabled={!ready || pending}
            >
              {action}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function TextField({
  text,
  hint,
  value,
  onChange,
  type = "text",
  long,
  most = 200,
  ...rest
}: {
  text: string;
  hint?: string;
  value: string;
  onChange: (value: string) => void;
  type?: string;
  long?: boolean;
  most?: number;
  min?: number | string;
  max?: number | string;
}) {
  return (
    <Labelled text={text} hint={hint}>
      {(id) =>
        long ? (
          <Textarea
            id={id}
            maxLength={most}
            value={value}
            onChange={(event) => onChange(event.target.value)}
          />
        ) : (
          <Input
            id={id}
            type={type}
            maxLength={most}
            autoComplete="off"
            value={value}
            onChange={(event) => onChange(event.target.value)}
            {...rest}
          />
        )
      }
    </Labelled>
  );
}

export function Pick({
  text,
  hint,
  ...rest
}: {
  text: string;
  hint?: string;
  value: string;
  onChange: (value: string) => void;
  options: Record<string, string>;
  none?: string;
}) {
  return (
    <Labelled text={text} hint={hint}>
      {(id) => <Choice id={id} {...rest} />}
    </Labelled>
  );
}

/** Buttons, not a list: a slip in a list of eight groups is too easy. */
export function GroupPick({
  text,
  hint,
  value,
  onChange,
}: {
  text: string;
  hint?: string;
  value: string;
  onChange: (group: string) => void;
}) {
  const id = useId();
  return (
    <fieldset aria-describedby={hint && id}>
      <legend className="mb-2 text-sm font-medium">{text}</legend>
      <div className="flex flex-wrap gap-2">
        {GROUPS.map((group) => (
          <Button
            key={group}
            type="button"
            className="min-w-16"
            variant={value === group ? "default" : "outline"}
            aria-pressed={value === group}
            onClick={() => onChange(group)}
          >
            {showGroup(group)}
          </Button>
        ))}
      </div>
      {hint && (
        <p id={id} className="mt-2 text-sm text-muted-foreground">
          {hint}
        </p>
      )}
    </fieldset>
  );
}

export function Tick({
  checked,
  onChange,
  children,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  children: ReactNode;
}) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-md border p-3 text-sm has-checked:bg-muted">
      <input
        type="checkbox"
        className="mt-0.5 size-4 shrink-0 accent-primary-700"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span>{children}</span>
    </label>
  );
}

/** Choices that start empty, so nobody accepts an answer they did not give. */
export function Answer<T extends string>({
  text,
  value,
  onChange,
  options,
}: {
  text: string;
  value: T | "";
  onChange: (value: T) => void;
  options: Record<T, string>;
}) {
  return (
    <fieldset className="flex flex-wrap items-center justify-between gap-2">
      <legend className="float-left mr-auto text-sm font-medium">{text}</legend>
      <span className="flex gap-2">
        {(Object.entries(options) as [T, string][]).map(([key, name]) => (
          <Button
            key={key}
            type="button"
            size="sm"
            variant={value === key ? "default" : "outline"}
            aria-pressed={value === key}
            onClick={() => onChange(key)}
          >
            {name}
          </Button>
        ))}
      </span>
    </fieldset>
  );
}

export function Warnings({ title, items }: { title?: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <Alert variant="warning">
      <AlertTriangle />
      {title && <AlertTitle>{title}</AlertTitle>}
      <AlertDescription>
        {items.map((item) => (
          <p key={item}>{item}</p>
        ))}
      </AlertDescription>
    </Alert>
  );
}

/** For something that can harm a patient now. */
export function Danger({ title, items }: { title: string; items: string[] }) {
  return (
    <Alert variant="destructive" className="border-2 border-red-600">
      <AlertTriangle />
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>
        {items.map((item) => (
          <p key={item}>{item}</p>
        ))}
      </AlertDescription>
    </Alert>
  );
}

export function GroupMark({ group }: { group: string }) {
  return (
    <span className="inline-block min-w-12 rounded border border-strong-border bg-background px-2 py-0.5 text-center text-sm font-bold whitespace-nowrap">
      {showGroup(group)}
    </span>
  );
}

export function StatusBadge({
  unit,
}: {
  unit: Pick<Unit, "status" | "expired"> & { stopped?: boolean };
}) {
  const t = useT();
  const { name, variant } = unitStatus(unit);
  return <Badge variant={variant}>{t(name)}</Badge>;
}

export function Nothing({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-lg border p-6 text-center text-sm text-muted-foreground">
      {children}
    </p>
  );
}

export function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-sm text-muted-foreground">{name}</dt>
      <dd className="text-sm font-medium [overflow-wrap:anywhere]">{children}</dd>
    </div>
  );
}
export function Facts({ children }: { children: ReactNode }) {
  return (
    <dl className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,11rem),1fr))] gap-3 rounded-lg border bg-card p-4">
      {children}
    </dl>
  );
}
