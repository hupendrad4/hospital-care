import { useState } from "react";
import { toast } from "sonner";

import { Section } from "@/components/Common";
import {
  Answer,
  Danger,
  FormDialog,
  GroupMark,
  GroupPick,
  Nothing,
  Pick,
  TextField,
  Warnings,
} from "@/components/Form";
import { ReasonDialog } from "@/components/ReasonDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { bloodbankPath } from "@/lib/api";
import { showGroup, usableSamples } from "@/lib/blood";
import { useApi, useBloodbank, useT, useWrite } from "@/lib/bloodbank";
import { formatDateTime, toDateTimeInput } from "@/lib/format";
import type { Blood, GroupTest, Match, People, Sample } from "@/types";

/** The tested group of one patient, and the samples and results behind it. */
export function PatientBlood({
  blood,
  encounter,
  closed,
}: {
  blood: Blood;
  encounter: string;
  closed?: boolean;
}) {
  const t = useT();
  const can = useBloodbank().config.permissions;
  const [adding, setAdding] = useState(false);
  const [testing, setTesting] = useState<Sample | null>(null);
  return (
    <Section
      title={t("Patient's blood group")}
      actions={
        !closed &&
        (can.manage || can.request || can.give) && (
          <Button size="sm" variant="outline" onClick={() => setAdding(true)}>
            {t("Record a sample")}
          </Button>
        )
      }
    >
      <GroupState blood={blood} />
      <Warnings items={blood.warnings} />
      {blood.samples.length > 0 && (
        <ul className="flex flex-col gap-2">
          {blood.samples.map((sample) => (
            <li key={sample.id} className="flex flex-col gap-2 rounded-lg border bg-card p-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  <b>{t("Sample {{number}}", { number: sample.number })}</b>
                  <span className="block text-muted-foreground">
                    {t("Taken by {{name}}, {{time}}", {
                      name: sample.collected_by,
                      time: formatDateTime(sample.collected_at),
                    })}
                  </span>
                </span>
                {can.manage && (
                  <Button size="sm" variant="outline" onClick={() => setTesting(sample)}>
                    {t("Enter blood group")}
                  </Button>
                )}
              </div>
              {sample.tests.map((test) => (
                <GroupLine key={test.id} test={test} open={blood.state === "one"} />
              ))}
              {sample.matches.map((match) => (
                <MatchLine key={match.id} match={match} />
              ))}
            </li>
          ))}
        </ul>
      )}
      {adding && <SampleDialog encounter={encounter} onClose={() => setAdding(false)} />}
      {testing && <GroupDialog sample={testing} onClose={() => setTesting(null)} />}
    </Section>
  );
}

function GroupState({ blood }: { blood: Blood }) {
  const t = useT();
  if (blood.state === "confirmed" && blood.group)
    return (
      <div className="flex flex-wrap items-center gap-3 rounded-lg border bg-card p-4">
        <span className="text-3xl font-bold">{showGroup(blood.group)}</span>
        <Badge variant="green">{t("Confirmed by the lab")}</Badge>
      </div>
    );
  if (blood.state === "conflict")
    return (
      <Danger
        title={t("Blood group not known: the results do not agree")}
        items={[t("Take new samples. A wrong result must be crossed out by a second person.")]}
      />
    );
  return (
    <Nothing>
      {blood.state === "one"
        ? t("Not confirmed yet. A second sample, taken and tested by other people, must give the same group.")
        : t("No blood group test yet. The group written at registration is never used for giving blood.")}
    </Nothing>
  );
}

const useVoid = (kind: "groups" | "matches") => {
  const t = useT();
  return useWrite(
    ({ id, ...body }: { id: string; step: string; reason: string }) => ({
      path: `${kind}/${id}/${body.step}/`,
      body: { reason: body.reason },
    }),
    () => toast.success(t("Saved")),
  );
};

function GroupLine({ test, open }: { test: GroupTest; open: boolean }) {
  const t = useT();
  const { config } = useBloodbank();
  const write = useVoid("groups");
  const mine = test.tested_by_id === config.user;
  return (
    <div className="flex flex-wrap items-center gap-2 border-t pt-2">
      <GroupMark group={test.group} />
      <span className="grow text-muted-foreground">
        {t("Tested by {{name}}, {{time}}", {
          name: test.tested_by,
          time: formatDateTime(test.tested_at),
        })}
        {test.accepted_by && (
          <span className="block">
            {t("One sample accepted by {{name}}: {{reason}}", {
              name: test.accepted_by,
              reason: test.accept_reason,
            })}
          </span>
        )}
      </span>
      {test.voided_by ? (
        <Crossed by={test.voided_by} reason={test.void_reason} />
      ) : (
        config.permissions.confirm &&
        !mine && (
          <span className="flex flex-wrap gap-2">
            {open && (
              <ReasonDialog
                action={t("Accept this single sample")}
                size="sm"
                pending={write.isPending}
                onConfirm={(reason) => write.mutate({ id: test.id, step: "accept", reason })}
              />
            )}
            <ReasonDialog
              action={t("Cross out")}
              size="sm"
              destructive
              pending={write.isPending}
              onConfirm={(reason) => write.mutate({ id: test.id, step: "void", reason })}
            />
          </span>
        )
      )}
    </div>
  );
}

export function MatchLine({ match, patient }: { match: Match; patient?: string }) {
  const t = useT();
  const { config } = useBloodbank();
  const write = useVoid("matches");
  return (
    <div className="flex flex-wrap items-center gap-2 border-t pt-2 text-sm">
      <Badge variant={match.compatible ? "green" : "danger"}>
        {match.compatible ? t("Matches") : t("Does NOT match")}
      </Badge>
      <span className="grow text-muted-foreground">
        {t("Cross-match with bag {{bag}}, by {{name}}", {
          bag: match.bag_number,
          name: match.tested_by,
        })}
        {patient && ` · ${patient}`}
        {match.compatible && (
          <span className="block">
            {match.too_old
              ? t("Too old now. It was good until {{time}}", { time: formatDateTime(match.valid_until) })
              : t("Good until {{time}}", { time: formatDateTime(match.valid_until) })}
          </span>
        )}
      </span>
      {match.voided_by ? (
        <Crossed by={match.voided_by} reason={match.void_reason} />
      ) : (
        config.permissions.confirm &&
        match.tested_by_id !== config.user && (
          <ReasonDialog
            action={t("Cross out")}
            size="sm"
            destructive
            pending={write.isPending}
            onConfirm={(reason) => write.mutate({ id: match.id, step: "void", reason })}
          />
        )
      )}
    </div>
  );
}

function Crossed({ by, reason }: { by: string; reason: string }) {
  const t = useT();
  return (
    <span className="text-red-700 dark:text-red-300">
      {t("Crossed out by {{name}}: {{reason}}", { name: by, reason })}
    </span>
  );
}

function SampleDialog({ encounter, onClose }: { encounter: string; onClose: () => void }) {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const [number, setNumber] = useState("");
  const [at, setAt] = useState(() => toDateTimeInput(new Date()));
  const [by, setBy] = useState(config.permissions.manage ? "" : config.user);
  const people = useApi<People>(bloodbankPath(facilityId, "people/"), {
    enabled: config.permissions.manage,
  });
  const save = useWrite(
    (body: object) => ({ path: `visits/${encounter}/samples/`, body }),
    () => {
      toast.success(t("Sample saved"));
      onClose();
    },
  );
  return (
    <FormDialog
      title={t("Record a sample")}
      text={t("Ask the patient their name and check the wrist band. Label the tube before you leave the bed.")}
      action={t("Save")}
      ready={Boolean(number && at && by)}
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() =>
        save.mutate({
          number,
          collected_at: new Date(at).toISOString(),
          collected_by: by,
        })
      }
    >
      <TextField text={t("Number on the tube")} value={number} onChange={setNumber} most={40} />
      <TextField text={t("Taken at")} type="datetime-local" value={at} onChange={setAt} />
      {config.permissions.manage && (
        <Pick
          text={t("Taken by")}
          value={by}
          onChange={setBy}
          options={Object.fromEntries((people.data?.staff ?? []).map((p) => [p.id, p.name]))}
        />
      )}
    </FormDialog>
  );
}

function GroupDialog({ sample, onClose }: { sample: Sample; onClose: () => void }) {
  const t = useT();
  const [group, setGroup] = useState("");
  const save = useWrite(
    (body: object) => ({ path: `samples/${sample.id}/group/`, body }),
    () => {
      toast.success(t("Result saved"));
      onClose();
    },
  );
  return (
    <FormDialog
      title={t("Blood group of sample {{number}}", { number: sample.number })}
      text={t("Enter only what your own test shows. Do not copy an older result.")}
      action={t("Save result")}
      ready={Boolean(group)}
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() => save.mutate({ group })}
    >
      <GroupPick text={t("Result")} value={group} onChange={setGroup} />
    </FormDialog>
  );
}

export function MatchDialog({
  unit,
  blood,
  onClose,
}: {
  unit: { id: string; bag_number: string };
  blood: Blood;
  onClose: () => void;
}) {
  const t = useT();
  const { config } = useBloodbank();
  const samples = usableSamples(blood, config.crossmatch_hours);
  const [sample, setSample] = useState("");
  const [result, setResult] = useState<"yes" | "no" | "">("");
  const [method, setMethod] = useState("");
  const save = useWrite(
    (body: object) => ({ path: "matches/", body }),
    () => {
      toast.success(t("Cross-match saved"));
      onClose();
    },
  );
  return (
    <FormDialog
      title={t("Cross-match with bag {{bag}}", { bag: unit.bag_number })}
      text={t("The result is good for {{hours}} hours from the time the sample was taken.", {
        hours: config.crossmatch_hours,
      })}
      action={t("Save result")}
      ready={Boolean(sample && result)}
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() =>
        save.mutate({ unit: unit.id, sample, compatible: result === "yes", method })
      }
    >
      {samples.length ? (
        <Pick
          text={t("Patient's sample")}
          value={sample}
          onChange={setSample}
          options={Object.fromEntries(
            samples.map((s) => [s.id, `${s.number}, ${formatDateTime(s.collected_at)}`]),
          )}
        />
      ) : (
        <Warnings items={[t("There is no fresh sample. Take one and record it first.")]} />
      )}
      <Answer
        text={t("Result")}
        value={result}
        onChange={setResult}
        options={{ yes: t("Matches"), no: t("Does NOT match") }}
      />
      <TextField text={t("Method (optional)")} value={method} onChange={setMethod} />
    </FormDialog>
  );
}
