import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useT } from "../context";
import { label as readable } from "../lib/labels";

/** Whether a checklist document is here, still awaited, or not needed. */
export function DocumentStatus({
  label,
  value,
  disabled,
  hasFile,
  onChange,
}: {
  label: string;
  value: string;
  disabled: boolean;
  hasFile: boolean;
  onChange: (value: string) => void;
}) {
  const t = useT();
  return (
    <Select value={value} disabled={disabled} onValueChange={onChange}>
      <SelectTrigger aria-label={label} className="w-44">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {["pending", "received", "not_applicable"].map((status) => (
          <SelectItem
            key={status}
            value={status}
            disabled={status === "received" && !hasFile}
          >
            {t(readable(status))}
            {status === "received" && !hasFile && ` (${t("upload the file first")})`}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
