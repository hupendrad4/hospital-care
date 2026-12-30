import { useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, PageShell, Section } from "@/components/Common";
import {
  Answer,
  Danger,
  Fact,
  Facts,
  FormDialog,
  GroupPick,
  StatusBadge,
  TextField,
  Warnings,
} from "@/components/Form";
import { IssueCard } from "@/components/IssueCard";
import { MatchLine } from "@/components/PatientBlood";
import { ReasonDialog } from "@/components/ReasonDialog";
import { UnitList } from "@/components/UnitList";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { bloodbankPath } from "@/lib/api";
import { COMPONENTS, EVENTS, showGroup } from "@/lib/blood";
import { useApi, useBloodbank, useT, useWrite } from "@/lib/bloodbank";
import { formatDateTime } from "@/lib/format";
import type { Donation, UnitPage as Data } from "@/types";

type Window = "tests" | "confirm" | "correct" | "storage";

export function UnitPage({ unitId }: { unitId: string }) {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const can = config.permissions;
  const [open, setOpen] = useState<Window | null>(null);
  const page = useApi<Data>(bloodbankPath(facilityId, `units/${unitId}/`));
  const discard = useWrite(
    (reason: string) => ({ path: `units/${unitId}/discard/`, body: { reason } }),
    () => toast.success(t("Bag discarded")),
  );
  const back = { to: `/facility/${facilityId}/blood-bank`, text: t("Blood bank") };
  if (page.error)
    return (
      <PageShell title={t("Bag")} back={back}>
        <ErrorState error={page.error} retry={() => void page.refetch()} />
      </PageShell>
    );
  if (!page.data) return <Loading />;
  const unit = page.data;
  const { donation, events = [], issues = [], matches = [], siblings = [] } = unit;
  const waiting = Boolean(donation && !donation.released_at && !donation.reactive);
  const mayDiscard =
    ["quarantine", "available", "returned"].includes(unit.status) ||
    (unit.status === "reserved" && unit.expired);
  const close = () => setOpen(null);
  return (
    <PageShell
      title={t("Bag {{number}}", { number: unit.bag_number })}
      back={back}
      actions={
        can.manage && (
          <>
            {donation && !donation.reactive && unit.status !== "discarded" && (
              <Button variant="outline" onClick={() => setOpen("tests")}>
                {t("Enter test results")}
              </Button>
            )}
            {waiting && (
              <Button variant="outline" onClick={() => setOpen("correct")}>
                {t("Correct the group")}
              </Button>
            )}
            {["quarantine", "available", "reserved"].includes(unit.status) && (
              <Button variant="outline" onClick={() => setOpen("storage")}>
                {t("Move")}
              </Button>
            )}
            {mayDiscard && (
              <ReasonDialog
                action={t("Discard bag")}
                destructive
                pending={discard.isPending}
                onConfirm={(reason) => discard.mutate(reason)}
              />
            )}
          </>
        )
      }
    >
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-3xl font-bold">{showGroup(unit.group)}</span>
        <span className="text-lg font-semibold">{t(COMPONENTS[unit.component])}</span>
        <StatusBadge
          unit={{
            ...unit,
            stopped: donation ? donation.reactive : unit.status !== "quarantine" && !unit.usable && !unit.expired,
          }}
        />
      </div>
      {donation?.reactive && (
        <Danger
          title={t("Do not use: a screening test was reactive")}
          items={[
            t("Every bag of this donation must be discarded. This cannot be undone."),
            ...(issues.length
              ? [t("A bag of this donation was given out. Tell the patient's doctor.")]
              : []),
          ]}
        />
      )}
      <Facts>
        <Fact name={t("Volume")}>{unit.volume_ml} ml</Fact>
        <Fact name={t("Expires")}>{formatDateTime(unit.expires_at)}</Fact>
        <Fact name={t("Storage place")}>{unit.storage || t("Not written")}</Fact>
        {donation && (
          <>
            <Fact name={t("Collected")}>{formatDateTime(donation.collected_at)}</Fact>
            <Fact name={t("Donation number")}>{donation.number}</Fact>
            <Fact name={t("From")}>
              {donation.source === "own" ? t("This hospital") : donation.source_name}
              <span className="block font-normal text-muted-foreground">
                {[t("Licence {{number}}", { number: donation.licence }), donation.reference]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            </Fact>
            {donation.donor && <Fact name={t("Donor")}>{donation.donor}</Fact>}
          </>
        )}
        {unit.reserved_for && <Fact name={t("Kept for")}>{unit.reserved_for.patient}</Fact>}
        {unit.discard_reason && <Fact name={t("Why discarded")}>{unit.discard_reason}</Fact>}
      </Facts>
      {donation && (
        <Section
          title={t("Screening tests")}
          actions={
            waiting &&
            can.confirm &&
            !donation.handled_by_you && (
              <Button disabled={donation.missing.length > 0} onClick={() => setOpen("confirm")}>
                {t("Confirm as second person")}
              </Button>
            )
          }
        >
          {waiting && (
            <Warnings
              items={[
                donation.missing.length
                  ? t("Results still missing: {{list}}", { list: donation.missing.join(", ") })
                  : donation.handled_by_you
                    ? t("All results are in. Someone who did not enter this bag or its tests must now confirm it.")
                    : t("All results are in. A second person must confirm them and the blood group."),
              ]}
            />
          )}
          {donation.tests.length > 0 && (
            <ul className="divide-y rounded-lg border bg-card text-sm">
              {donation.tests.map((test, index) => (
                <li key={index} className="flex flex-wrap items-center gap-3 p-3">
                  <b className="min-w-40">{test.name}</b>
                  <Badge variant={test.reactive ? "danger" : "green"}>
                    {test.reactive ? t("REACTIVE") : t("Non-reactive")}
                  </Badge>
                  <span className="text-muted-foreground">
                    {[
                      test.from_label ? t("From the label") : t("Tested here"),
                      test.method,
                      test.tested_by,
                      formatDateTime(test.tested_at),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {donation.released_at && (
            <p className="text-sm text-muted-foreground">
              {t("Tests and group {{group}} confirmed by {{name}}, {{time}}", {
                group: showGroup(donation.group),
                name: donation.released_by,
                time: formatDateTime(donation.released_at),
              })}
            </p>
          )}
        </Section>
      )}
      {issues.length > 0 && (
        <Section title={t("Patients")}>
          <ul className="flex flex-col gap-3">
            {issues.map((issue) => (
              <IssueCard key={issue.id} issue={issue} />
            ))}
          </ul>
        </Section>
      )}
      {matches.length > 0 && (
        <Section title={t("Cross-matches")}>
          <div className="flex flex-col gap-2 rounded-lg border bg-card p-3">
            {matches.map((match) => (
              <MatchLine key={match.id} match={match} patient={match.patient} />
            ))}
          </div>
        </Section>
      )}
      {siblings.length > 0 && (
        <Section title={t("Other bags of the same donation")}>
          <UnitList units={siblings} />
        </Section>
      )}
      {events.length > 0 && (
        <Section title={t("What happened to this bag")}>
          <ol className="divide-y rounded-lg border bg-card text-sm">
            {events.map((event, index) => (
              <li key={index} className="flex flex-wrap gap-x-3 gap-y-1 p-3">
                <span className="min-w-44 text-muted-foreground">{formatDateTime(event.at)}</span>
                <span className="grow [overflow-wrap:anywhere]">
                  <b>{t(EVENTS[event.action] ?? event.action)}</b>
                  {event.note && `: ${event.note}`}
                  {event.patient && ` (${event.patient})`}
                </span>
                <span className="text-muted-foreground">{event.who}</span>
              </li>
            ))}
          </ol>
        </Section>
      )}
      {donation && open === "tests" && (
        <TestsDialog unitId={unitId} donation={donation} onClose={close} />
      )}
      {open === "confirm" && <ConfirmDialog unitId={unitId} onClose={close} />}
      {open === "correct" && <CorrectDialog unitId={unitId} onClose={close} />}
      {open === "storage" && (
        <StorageDialog unitId={unitId} storage={unit.storage} onClose={close} />
      )}
    </PageShell>
  );
}

function TestsDialog({
  unitId,
  donation,
  onClose,
}: {
  unitId: string;
  donation: Donation;
  onClose: () => void;
}) {
  const t = useT();
  const { config } = useBloodbank();
  const [results, setResults] = useState<Record<string, "reactive" | "non_reactive">>({});
  const [origin, setOrigin] = useState<"label" | "here" | "">("");
  const [method, setMethod] = useState("");
  const done = donation.tests.map((test) => test.test);
  const reactive = Object.values(results).includes("reactive");
  const save = useWrite(
    (body: object) => ({ path: `units/${unitId}/tests/`, body }),
    () => {
      toast.success(t("Results saved"));
      onClose();
    },
  );
  return (
    <FormDialog
      title={t("Test results of donation {{number}}", { number: donation.number })}
      text={
        donation.released_at
          ? t("These tests were already confirmed. Use this only to report a result that is reactive after all.")
          : t("The results count for every bag of this donation. Leave a test open if you have no result.")
      }
      action={reactive ? t("Save and stop every bag") : t("Save results")}
      destructive={reactive}
      ready={Object.keys(results).length > 0 && Boolean(origin)}
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() => save.mutate({ results, from_label: origin === "label", method })}
    >
      {Object.entries(config.tests).map(([key, name]) => (
        <Answer
          key={key}
          text={done.includes(key) ? `${name} (${t("already entered")})` : name}
          value={results[key] ?? ""}
          onChange={(value) => setResults({ ...results, [key]: value })}
          options={{ non_reactive: t("Non-reactive"), reactive: t("REACTIVE") }}
        />
      ))}
      <Answer
        text={t("Where the results come from")}
        value={origin}
        onChange={setOrigin}
        options={{ label: t("Label of the blood centre"), here: t("Tested here") }}
      />
      <TextField text={t("Test kit and batch (optional)")} value={method} onChange={setMethod} />
      {reactive && (
        <Danger
          title={t("A reactive result cannot be taken back")}
          items={[t("Every bag of this donation is stopped now and can only be discarded.")]}
        />
      )}
    </FormDialog>
  );
}

function ConfirmDialog({ unitId, onClose }: { unitId: string; onClose: () => void }) {
  const t = useT();
  const [group, setGroup] = useState("");
  const save = useWrite(
    (body: object) => ({ path: `units/${unitId}/confirm/`, body }),
    () => {
      toast.success(t("Confirmed. The bags are ready to use."));
      onClose();
    },
  );
  return (
    <FormDialog
      title={t("Confirm as second person")}
      text={t("Compare every test result with the label or the lab paper. Then enter the blood group from the bag or your own test, not from this screen.")}
      action={t("The results are right, confirm")}
      ready={Boolean(group)}
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() => save.mutate({ group })}
    >
      <GroupPick text={t("Blood group on the bag")} value={group} onChange={setGroup} />
    </FormDialog>
  );
}

function CorrectDialog({ unitId, onClose }: { unitId: string; onClose: () => void }) {
  const t = useT();
  const [group, setGroup] = useState("");
  const [reason, setReason] = useState("");
  const save = useWrite(
    (body: object) => ({ path: `units/${unitId}/correct/`, body }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  return (
    <FormDialog
      title={t("Correct the group")}
      text={t("This changes every bag of the donation. Someone else must still confirm it.")}
      action={t("Save")}
      ready={Boolean(group && reason.trim())}
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() => save.mutate({ group, reason })}
    >
      <GroupPick text={t("Right blood group")} value={group} onChange={setGroup} />
      <TextField text={t("Why")} value={reason} onChange={setReason} most={1000} />
    </FormDialog>
  );
}

function StorageDialog({
  unitId,
  storage,
  onClose,
}: {
  unitId: string;
  storage: string;
  onClose: () => void;
}) {
  const t = useT();
  const [place, setPlace] = useState(storage);
  const save = useWrite(
    (body: object) => ({ path: `units/${unitId}/storage/`, body }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  return (
    <FormDialog
      title={t("Where is the bag now?")}
      action={t("Save")}
      ready={Boolean(place.trim())}
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() => save.mutate({ storage: place })}
    >
      <TextField text={t("Storage place")} hint={t("Such as Refrigerator 1, shelf 2")} value={place} onChange={setPlace} most={100} />
    </FormDialog>
  );
}
