import { AlertCircle } from "lucide-react";
import { useId, useState, type FormEvent, type ReactNode } from "react";
import { toast } from "sonner";
import { Alert, AlertDescription } from "@/components/ui/alert";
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
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useT } from "../context";

export type Values = Record<string, string>;

export interface FieldSpec {
  name: string;
  label: string;
  type?: "text" | "money" | "date" | "email" | "tel" | "textarea" | "select";
  options?: { value: string; label: string }[];
  required?: boolean;
  hint?: string;
  max?: string;
  min?: string;
}

export function Field({
  spec,
  value,
  onChange,
}: {
  spec: FieldSpec;
  value: string;
  onChange: (value: string) => void;
}) {
  const t = useT();
  const id = useId();
  const { type = "text", required, hint } = spec;
  const described = hint ? `${id}-hint` : undefined;
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <Label htmlFor={id}>
        {spec.label}
        {required && (
          <span className="text-destructive" aria-hidden>
            *
          </span>
        )}
      </Label>
      {type === "textarea" ? (
        <Textarea
          id={id}
          value={value}
          required={required}
          aria-describedby={described}
          onChange={(event) => onChange(event.target.value)}
        />
      ) : type === "select" ? (
        <Select value={value} onValueChange={onChange} required={required}>
          <SelectTrigger
            id={id}
            className="w-full"
            aria-describedby={described}
          >
            <SelectValue placeholder={t("Select")} />
          </SelectTrigger>
          <SelectContent>
            {spec.options?.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      ) : (
        <Input
          id={id}
          type={type === "money" ? "text" : type}
          inputMode={type === "money" ? "decimal" : undefined}
          pattern={type === "money" ? "\\d{1,14}(\\.\\d{1,2})?" : undefined}
          title={
            type === "money"
              ? t("Enter an amount such as 12500 or 12500.50")
              : undefined
          }
          value={value}
          required={required}
          min={spec.min}
          max={spec.max}
          aria-describedby={described}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
      {hint && (
        <p id={described} className="text-sm text-muted-foreground">
          {hint}
        </p>
      )}
    </div>
  );
}

/** A button that opens a form. The form stays open, with its values, on error. */
export function ActionDialog({
  trigger,
  title,
  description,
  fields = [],
  initial = {},
  submitLabel,
  variant = "outline",
  destructive = false,
  wide = false,
  onSubmit,
  children,
}: {
  trigger: ReactNode;
  title: string;
  description?: string;
  fields?: FieldSpec[];
  initial?: Values;
  submitLabel?: string;
  variant?: "primary" | "outline" | "ghost";
  destructive?: boolean;
  wide?: boolean;
  onSubmit: (values: Values) => Promise<unknown>;
  children?: ReactNode;
}) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState<Values>(initial);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const show = () => {
    setValues(initial);
    setError("");
    setOpen(true);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    // Portalled forms still bubble through React to any form around them.
    event.stopPropagation();
    if (saving) return;
    setSaving(true);
    setError("");
    try {
      await onSubmit(values);
      setOpen(false);
      toast.success(t("Saved"));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : t("Could not save"));
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <Button type="button" variant={variant} onClick={show}>
        {trigger}
      </Button>
      <Dialog open={open} onOpenChange={(next) => !saving && setOpen(next)}>
        <DialogContent
          className={
            wide
              ? "max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-2xl"
              : "max-h-[calc(100dvh-2rem)] overflow-y-auto"
          }
        >
          <form onSubmit={submit} className="flex min-w-0 flex-col gap-4">
            <DialogHeader>
              <DialogTitle>{title}</DialogTitle>
              {description && (
                <DialogDescription>{description}</DialogDescription>
              )}
            </DialogHeader>
            {children}
            {fields.map((spec) => (
              <Field
                key={spec.name}
                spec={spec}
                value={values[spec.name] ?? ""}
                onChange={(value) =>
                  setValues((old) => ({ ...old, [spec.name]: value }))
                }
              />
            ))}
            {error && (
              <Alert variant="destructive">
                <AlertCircle />
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            )}
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                disabled={saving}
                onClick={() => setOpen(false)}
              >
                {t("Close")}
              </Button>
              <Button
                type="submit"
                variant={destructive ? "destructive" : "primary"}
                disabled={saving}
              >
                {saving ? t("Saving") : (submitLabel ?? t("Save"))}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}

/** Empty text becomes null, so clearing a field clears it on the server. */
export function toBody(values: Values): Record<string, string | null> {
  return Object.fromEntries(
    Object.entries(values).map(([key, value]) => [key, value.trim() || null]),
  );
}
