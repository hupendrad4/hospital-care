import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";

import {
  Answer,
  Danger,
  FormDialog,
  GroupMark,
  Pick,
  StatusBadge,
  TextField,
  Tick,
  Warnings,
} from "@/components/Form";
import { UnitLink } from "@/components/UnitList";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { COMPONENTS, mayStart, REACTIONS, showGroup, tidyNumber } from "@/lib/blood";
import { useBloodbank, useT, useWrite } from "@/lib/bloodbank";
import { formatDateTime } from "@/lib/format";
import type { Issue } from "@/types";

type Window = "check" | "start" | "end" | "reaction" | "return";

/** One bag given out for a patient: bedside checks, start, end, reaction, return. */
export function IssueCard({
  issue,
  bedside = false,
  onRequestPage = false,
  onMatch,
}: {
  issue: Issue;
  /** Shown on the patient's own page, where blood is given. */
  bedside?: boolean;
  onRequestPage?: boolean;
  onMatch?: () => void;
}) {
  const t = useT();
  const { facilityId, config } = useBloodbank();
  const bank = config.permissions.manage || config.permissions.confirm;
  const [open, setOpen] = useState<Window | null>(null);
  const { unit, problems, emergency } = issue;
  const give = bedside && config.permissions.give;
  const waiting = !issue.started_at && !issue.returned_at;
  const running = Boolean(issue.started_at) && !issue.ended_at;
  const close = () => setOpen(null);
  return (
    <li className="flex flex-col gap-3 rounded-lg border bg-card p-4 text-sm">
      <div className="flex flex-wrap items-center gap-3">
        <GroupMark group={unit.group} />
        <span className="min-w-40 grow">
          <UnitLink id={unit.id}>{unit.bag_number}</UnitLink>
          <span className="block text-muted-foreground">
            {t(COMPONENTS[unit.component])} · {unit.volume_ml} ml
            {!bedside && ` · ${issue.patient.name}`}
          </span>
        </span>
        {emergency && <Badge variant="danger">{t("EMERGENCY, not fully checked")}</Badge>}
        {running ? (
          <Badge variant="warning">{t("Transfusion running")}</Badge>
        ) : (
          <StatusBadge unit={{ ...unit, expired: false }} />
        )}
      </div>
      {problems.length > 0 && (
        <Danger
          title={
            running
              ? t("STOP THE TRANSFUSION and call the doctor")
              : issue.started_at
                ? t("Tell the doctor: this bag was not right for the patient")
                : t("DO NOT GIVE THIS BAG")
          }
          items={problems}
        />
      )}
      {emergency && (
        <p className="rounded-md border border-red-300 p-2 dark:border-red-800">
          {t("Accepted by {{doctor}}: {{reason}}", emergency)}
          <span className="block text-muted-foreground">{emergency.accepted.join(" · ")}</span>
        </p>
      )}
      {issue.needs_match && (
        <Warnings items={[t("The cross-match must still be done now. Tell the ward if it does not match.")]} />
      )}
      {!issue.returned_at && <Warnings items={issue.warnings} />}
      {issue.charge_problem && !bedside && (
        <Warnings title={t("For billing")} items={[issue.charge_problem]} />
      )}
      <ul className="text-muted-foreground">
        <li>
          {t("Given out {{time}} by {{by}}, taken by {{taker}}", {
            time: formatDateTime(issue.issued_at),
            by: issue.issued_by,
            taker: issue.taken_by,
          })}
        </li>
        {issue.checks.map((check) => (
          <li key={check.at}>
            {t("Checked at the bed by {{name}}, {{time}}", {
              name: check.name,
              time: formatDateTime(check.at),
            })}
            {waiting && !check.fresh && ` (${t("too long ago, check again")})`}
          </li>
        ))}
        {issue.started_at && (
          <li>
            {t("Started {{time}} by {{name}}", {
              time: formatDateTime(issue.started_at),
              name: issue.started_by,
            })}
          </li>
        )}
        {issue.ended_at && (
          <li>
            {t("Ended {{time}} by {{name}}", {
              time: formatDateTime(issue.ended_at),
              name: issue.ended_by,
            })}
            {issue.given_ml !== null && ` · ${issue.given_ml} ml`}
          </li>
        )}
        {issue.returned_at && (
          <li>
            {t("Came back {{time}}, received by {{name}}", {
              time: formatDateTime(issue.returned_at),
              name: issue.returned_by,
            })}
            {issue.return_note && `: ${issue.return_note}`}
          </li>
        )}
      </ul>
      {issue.reactions.map((reaction) => (
        <Danger
          key={reaction.noticed_at + reaction.kind}
          title={t("Reaction: {{kind}}", { kind: t(REACTIONS[reaction.kind]) })}
          items={[
            `${formatDateTime(reaction.noticed_at)}, ${reaction.reported_by}`,
            reaction.action_taken,
            ...(reaction.stopped ? [t("The transfusion was stopped.")] : []),
          ]}
        />
      ))}
      <div className="flex flex-wrap gap-2 empty:[display:none]">
        {bank && !bedside && !onRequestPage && (
          <Button size="sm" variant={issue.needs_match ? "default" : "outline"} asChild>
            <Link to={`/facility/${facilityId}/blood-bank/requests/${issue.request}`}>
              {issue.needs_match ? t("Record sample and cross-match") : t("Open request")}
            </Link>
          </Button>
        )}
        {give && waiting && !problems.length && (
          <>
            <Button size="sm" variant="outline" onClick={() => setOpen("check")}>
              {t("Check at the bed")}
            </Button>
            <Button size="sm" disabled={!mayStart(issue.checks)} onClick={() => setOpen("start")}>
              {t("Start transfusion")}
            </Button>
          </>
        )}
        {give && running && (
          <Button size="sm" onClick={() => setOpen("end")}>
            {t("End transfusion")}
          </Button>
        )}
        {give && issue.started_at && (
          <Button size="sm" variant="destructive" onClick={() => setOpen("reaction")}>
            {t("Record a reaction")}
          </Button>
        )}
        {onMatch && config.permissions.manage && emergency && !issue.returned_at && (
          <Button size="sm" onClick={onMatch}>
            {t("Enter cross-match")}
          </Button>
        )}
        {!bedside && config.permissions.manage && !issue.returned_at && !running && (
          <Button size="sm" variant="outline" onClick={() => setOpen("return")}>
            {t("Bag came back")}
          </Button>
        )}
      </div>
      {give && waiting && !problems.length && (
        <p className="text-muted-foreground">
          {t("Two people must check, each signed in as themselves. Then one of them starts.")}
        </p>
      )}
      {open === "check" && <CheckDialog issue={issue} onClose={close} />}
      {open === "start" && <StartDialog issue={issue} onClose={close} />}
      {open === "end" && <EndDialog issue={issue} onClose={close} />}
      {open === "reaction" && <ReactionDialog issue={issue} onClose={close} />}
      {open === "return" && <ReturnDialog issue={issue} onClose={close} />}
    </li>
  );
}

interface StepProps {
  issue: Issue;
  onClose: () => void;
}

const useStep = <T,>(issue: Issue, step: string, onDone: (result: T) => void) =>
  useWrite((body: object) => ({ path: `issues/${issue.id}/${step}/`, body }), onDone);

function CheckDialog({ issue, onClose }: StepProps) {
  const t = useT();
  const [bag, setBag] = useState("");
  const [name, setName] = useState(false);
  const [second, setSecond] = useState(false);
  const [label, setLabel] = useState(false);
  const save = useStep(issue, "check", () => {
    toast.success(t("Your check is saved"));
    onClose();
  });
  const wrong = Boolean(bag) && tidyNumber(bag) !== issue.unit.bag_number;
  return (
    <FormDialog
      title={t("Check at the bed")}
      text={t("Do this next to the patient, just before the start. Do your own check, not your colleague's.")}
      action={t("I checked everything")}
      ready={Boolean(bag) && !wrong && name && second && label}
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() =>
        save.mutate({
          bag_number: bag,
          name_confirmed: name,
          second_id_confirmed: second,
          group_and_expiry_confirmed: label,
        })
      }
    >
      <TextField text={t("Scan or type the number on the bag")} value={bag} onChange={setBag} most={40} />
      {wrong && (
        <Danger
          title={t("STOP. This is not the bag for this patient.")}
          items={[t("Do not give it. Tell the blood bank now.")]}
        />
      )}
      <Tick checked={name} onChange={setName}>
        {t("The patient said their name, or the wrist band shows it: {{name}}", {
          name: issue.patient.name,
        })}
      </Tick>
      <Tick checked={second} onChange={setSecond}>
        {t("A second detail is right too, such as date of birth or hospital number")}
      </Tick>
      <Tick checked={label} onChange={setLabel}>
        {t("The bag shows {{group}}, is not past {{time}}, looks normal, and its paper names this patient", {
          group: showGroup(issue.unit.group),
          time: formatDateTime(issue.unit.expires_at),
        })}
      </Tick>
    </FormDialog>
  );
}

function StartDialog({ issue, onClose }: StepProps) {
  const t = useT();
  const save = useStep(issue, "start", () => {
    toast.success(t("Transfusion started"));
    onClose();
  });
  return (
    <FormDialog
      title={t("Start this transfusion?")}
      text={t("Bag {{bag}} for {{name}}. After this the bag can never go back to stock.", {
        bag: issue.unit.bag_number,
        name: issue.patient.name,
      })}
      action={t("Start transfusion")}
      ready
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() => save.mutate({})}
    >
      <p className="text-sm">{t("Stay with the patient at the beginning and watch for a reaction.")}</p>
    </FormDialog>
  );
}

const amount = (text: string) => (text ? Number(text) : null);

function EndDialog({ issue, onClose }: StepProps) {
  const t = useT();
  const [ml, setMl] = useState(String(issue.unit.volume_ml));
  const save = useStep(issue, "end", () => {
    toast.success(t("Transfusion ended"));
    onClose();
  });
  return (
    <FormDialog
      title={t("End transfusion")}
      text={t("If the patient had a reaction, go back and record the reaction instead.")}
      action={t("End transfusion")}
      ready
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() => save.mutate({ given_ml: amount(ml) })}
    >
      <TextField text={t("Given, in ml")} type="number" min={0} max={issue.unit.volume_ml} value={ml} onChange={setMl} />
    </FormDialog>
  );
}

function ReactionDialog({ issue, onClose }: StepProps) {
  const t = useT();
  const running = !issue.ended_at;
  const [kind, setKind] = useState("");
  const [action, setAction] = useState("");
  const [stop, setStop] = useState<"yes" | "no" | "">(running ? "" : "no");
  const [ml, setMl] = useState("");
  const save = useStep(issue, "reaction", () => {
    toast.success(t("Reaction saved"));
    onClose();
  });
  return (
    <FormDialog
      title={t("Record a reaction")}
      text={t("Look after the patient first. Then write it down here, tell the doctor and send the bag back to the blood bank.")}
      action={t("Save reaction")}
      destructive
      ready={Boolean(kind && action.trim() && stop)}
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() =>
        save.mutate({
          kind,
          action_taken: action,
          stop: stop === "yes",
          given_ml: stop === "yes" ? amount(ml) : null,
        })
      }
    >
      <Pick
        text={t("What happened")}
        value={kind}
        onChange={setKind}
        options={Object.fromEntries(
          Object.entries(REACTIONS).map(([key, name]) => [key, t(name)]),
        )}
      />
      <TextField text={t("What was done")} long value={action} onChange={setAction} most={2000} />
      {running && (
        <Answer
          text={t("Was the transfusion stopped?")}
          value={stop}
          onChange={setStop}
          options={{ yes: t("Yes, stopped"), no: t("No, it goes on") }}
        />
      )}
      {running && stop === "yes" && (
        <TextField text={t("Given before it was stopped, in ml")} type="number" min={0} max={issue.unit.volume_ml} value={ml} onChange={setMl} />
      )}
    </FormDialog>
  );
}

type YesNo = "yes" | "no" | "";

function ReturnDialog({ issue, onClose }: StepProps) {
  const t = useT();
  const { config } = useBloodbank();
  const used = Boolean(issue.started_at);
  const [cold, setCold] = useState<YesNo>("");
  const [closed, setClosed] = useState<YesNo>("");
  const [normal, setNormal] = useState<YesNo>("");
  const [thawed, setThawed] = useState<YesNo>("");
  const [note, setNote] = useState("");
  const save = useStep<{ usable: boolean; charge_problem: string }>(
    issue,
    "return",
    (result) => {
      if (used) toast.success(t("Saved. This bag must not be used again."));
      else if (result.usable) toast.success(t("The bag is back in stock"));
      else toast.warning(t("The bag cannot be used again and is now discarded"));
      if (result.charge_problem) toast.warning(result.charge_problem);
      onClose();
    },
  );
  const yesNo = { yes: t("Yes"), no: t("No") };
  return (
    <FormDialog
      title={t("Bag {{bag}} came back", { bag: issue.unit.bag_number })}
      text={
        used
          ? t("This bag was started, so it can never be used again. Keep it for the reaction tests, then discard it.")
          : t("It goes back to stock only within {{minutes}} minutes and if every answer is good. Otherwise it is discarded now.", {
              minutes: config.return_minutes,
            })
      }
      action={t("Save return")}
      ready={used || Boolean(cold && closed && normal && thawed)}
      pending={save.isPending}
      onClose={onClose}
      onSubmit={() =>
        save.mutate({
          kept_cold: cold === "yes",
          unopened: closed === "yes",
          looks_normal: normal === "yes",
          thawed: thawed !== "no",
          note,
        })
      }
    >
      {!used && (
        <>
          <Answer text={t("Was it kept at the right temperature all the time?")} value={cold} onChange={setCold} options={yesNo} />
          <Answer text={t("Is the bag closed and never opened?")} value={closed} onChange={setClosed} options={yesNo} />
          <Answer text={t("Does it look normal?")} value={normal} onChange={setNormal} options={yesNo} />
          <Answer text={t("Was it frozen and then thawed?")} value={thawed} onChange={setThawed} options={yesNo} />
        </>
      )}
      <TextField text={t("Note (optional)")} long value={note} onChange={setNote} most={1000} />
    </FormDialog>
  );
}
