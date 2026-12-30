import { useState } from "react";

import { Choice, ErrorState, Labelled, Section } from "@/components/Common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { carePath } from "@/lib/api";
import { useApi, useT, useTheatre, useWrite } from "@/lib/theatre";
import type { Page, SurgeryCase } from "@/types";

const CANCELLED = ["entered_in_error", "not_billable", "aborted"];

export function Charge({ item }: { item: SurgeryCase }) {
  const t = useT();
  const { facilityId, config } = useTheatre();
  const [slug, setSlug] = useState("");
  const charge = item.charge_item;
  const canCharge =
    config.permissions.charge &&
    item.status === "completed" &&
    (!charge || CANCELLED.includes(charge.status));
  const definitions = useApi<Page<{ slug: string; title: string }>>(
    carePath(facilityId, "charge_item_definition/?status=active&limit=200"),
    { enabled: canCharge },
  );
  const create = useWrite<void>(() => ({
    path: `cases/${item.id}/charge/`,
    body: { charge_item_definition: slug },
  }));
  if (!charge && !canCharge) return null;
  return (
    <Section title={t("Billing")}>
      {charge && (
        <p className="flex flex-wrap items-center gap-2 text-sm">
          {charge.title}
          <span className="font-semibold tabular-nums">
            {new Intl.NumberFormat("en-IN", {
              style: "currency",
              currency: "INR",
            }).format(Number(charge.total_price))}
          </span>
          <Badge variant="neutral">{charge.status.replaceAll("_", " ")}</Badge>
        </p>
      )}
      {canCharge && (
        <div className="flex max-w-xl flex-col gap-2">
          {definitions.error && <ErrorState error={definitions.error} />}
          <Labelled text={t("Charge definition")}>
            {(id) => (
              <Choice
                id={id}
                value={slug}
                onChange={setSlug}
                options={Object.fromEntries(
                  (definitions.data?.results ?? []).map((d) => [d.slug, d.title]),
                )}
              />
            )}
          </Labelled>
          <Button
            className="self-start"
            disabled={!slug || create.isPending}
            onClick={() => create.mutate()}
          >
            {t("Create charge item")}
          </Button>
        </div>
      )}
    </Section>
  );
}
