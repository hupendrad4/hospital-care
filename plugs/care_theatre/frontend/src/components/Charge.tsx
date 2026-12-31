import { useDeferredValue, useState } from "react";

import { Choice, ErrorState, Labelled, Section } from "@/components/Common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { carePath } from "@/lib/api";
import { useApi, useT, useTheatre, useWrite } from "@/lib/theatre";
import type { Page, SurgeryCase } from "@/types";

const CANCELLED = ["entered_in_error", "not_billable", "aborted"];

type Definition = { slug: string; title: string };

export function Charge({ item }: { item: SurgeryCase }) {
  const t = useT();
  const { facilityId, config } = useTheatre();
  const [chosen, setChosen] = useState<Definition>();
  const [find, setFind] = useState("");
  const title = useDeferredValue(find.trim());
  const charge = item.charge_item;
  const canCharge =
    config.permissions.charge &&
    item.status === "completed" &&
    (!charge || CANCELLED.includes(charge.status));
  const definitions = useApi<Page<Definition>>(
    carePath(
      facilityId,
      `charge_item_definition/?status=active&limit=200${title ? `&title=${encodeURIComponent(title)}` : ""}`,
    ),
    { enabled: canCharge },
  );
  const create = useWrite<void>(() => ({
    path: `cases/${item.id}/charge/`,
    body: { charge_item_definition: chosen?.slug },
  }));
  const found = definitions.data?.results ?? [];
  // What was chosen stays in the list when a new search does not find it.
  const options = chosen && !found.some((d) => d.slug === chosen.slug) ? [chosen, ...found] : found;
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
          <Labelled text={t("Search the rate list")}>
            {(id) => (
              <Input id={id} type="search" value={find} onChange={(e) => setFind(e.target.value)} />
            )}
          </Labelled>
          <Labelled text={t("Charge definition")}>
            {(id) => (
              <Choice
                id={id}
                value={chosen?.slug ?? ""}
                onChange={(slug) => setChosen(options.find((d) => d.slug === slug))}
                options={Object.fromEntries(
                  options.map((d) => [d.slug, d.title]),
                )}
              />
            )}
          </Labelled>
          <Button
            className="self-start"
            disabled={!chosen || create.isPending}
            onClick={() => create.mutate()}
          >
            {t("Create charge item")}
          </Button>
        </div>
      )}
    </Section>
  );
}
