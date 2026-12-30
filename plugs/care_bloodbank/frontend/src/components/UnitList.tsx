import { Link } from "@tanstack/react-router";

import { GroupMark, StatusBadge } from "@/components/Form";
import { Badge } from "@/components/ui/badge";
import { COMPONENTS } from "@/lib/blood";
import { useBloodbank, useT } from "@/lib/bloodbank";
import { formatDateTime } from "@/lib/format";
import type { Unit } from "@/types";

export function UnitLink({ id, children }: { id: string; children: string }) {
  const { facilityId } = useBloodbank();
  return (
    <Link
      to={`/facility/${facilityId}/blood-bank/units/${id}`}
      className="font-semibold text-blue-700 underline underline-offset-4 dark:text-blue-300"
    >
      {children}
    </Link>
  );
}

export function UnitList({ units }: { units: Unit[] }) {
  const t = useT();
  return (
    <ul className="divide-y rounded-lg border bg-card">
      {units.map((unit) => (
        <li key={unit.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
          <GroupMark group={unit.group} />
          <span className="min-w-40 grow">
            <UnitLink id={unit.id}>{unit.bag_number}</UnitLink>
            <span className="block text-muted-foreground">
              {t(COMPONENTS[unit.component])} · {unit.volume_ml} ml
              {unit.storage && ` · ${unit.storage}`}
            </span>
          </span>
          <span className="text-muted-foreground">
            {t("Expires {{time}}", { time: formatDateTime(unit.expires_at) })}
          </span>
          <StatusBadge
            unit={{
              ...unit,
              stopped:
                unit.reactive ||
                (unit.status !== "quarantine" && !unit.usable && !unit.expired),
            }}
          />
          {unit.reactive && unit.status !== "discarded" && (
            <Badge variant="danger">{t("REACTIVE, discard it")}</Badge>
          )}
        </li>
      ))}
    </ul>
  );
}
