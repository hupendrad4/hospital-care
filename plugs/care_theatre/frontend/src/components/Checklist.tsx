import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Section } from "@/components/Common";
import { formatDateTime, userName } from "@/lib/format";
import { ANSWER, NEXT, STAGES } from "@/lib/labels";
import { useT, useTheatre, useWrite } from "@/lib/theatre";
import type { Answer, Signoff, Stage, SurgeryCase } from "@/types";

export function Checklists({ item }: { item: SurgeryCase }) {
  const t = useT();
  const { config } = useTheatre();
  const active = (stage: Stage) =>
    item.signoffs.find((s) => s.stage === stage && !s.voided_at);
  const current = NEXT[item.status]?.stage;
  const voided = item.signoffs.filter((s) => s.voided_at);
  return (
    <Section title={t("Checklists")}>
      <div className="divide-y rounded-md border">
        {STAGES.map((stage) => {
          const signed = active(stage);
          return (
            <div key={stage} className="flex flex-col gap-3 p-4">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-semibold">
                  {t(config.checklists.stages[stage].title)}
                </h3>
                {signed ? (
                  <Badge variant="green">{t("Signed")}</Badge>
                ) : (
                  <Badge variant="neutral">{t("Not signed")}</Badge>
                )}
              </div>
              {signed ? (
                <Signed signoff={signed} />
              ) : stage === current && config.permissions.sign_checklist ? (
                <SignForm key={`${item.id}-${stage}`} caseId={item.id} stage={stage} />
              ) : (
                <p className="text-sm text-muted-foreground">
                  {stage === current
                    ? t("You do not have permission to sign this.")
                    : t("This is signed at a different stage of the case.")}
                </p>
              )}
            </div>
          );
        })}
      </div>
      {voided.length > 0 && (
        <details className="text-sm">
          <summary className="min-h-11 cursor-pointer py-2">
            {t("Voided sign-offs")}
          </summary>
          <ul className="divide-y rounded-md border">
            {voided.map((s) => (
              <li key={s.id} className="p-3 text-muted-foreground">
                {t(config.checklists.stages[s.stage].title)} ·{" "}
                <span className="line-through">
                  {userName(s.signed_by)}, {formatDateTime(s.signed_at)}
                </span>{" "}
                · {t("Voided")}: {s.void_reason}
              </li>
            ))}
          </ul>
        </details>
      )}
    </Section>
  );
}

function Signed({ signoff }: { signoff: Signoff }) {
  const t = useT();
  const exceptions = signoff.items.filter((i) => i.response !== "confirmed");
  return (
    <div className="flex flex-col gap-2 text-sm">
      <p>
        {t("Signed by {{name}} on {{time}}", {
          name: userName(signoff.signed_by),
          time: formatDateTime(signoff.signed_at),
          interpolation: { escapeValue: false },
        })}
      </p>
      {exceptions.map((i) => (
        <p key={i.key}>
          <span className="font-semibold">{t(ANSWER[i.response])}</span>:{" "}
          {t(i.text)} {i.note && `(${i.note})`}
        </p>
      ))}
      <details>
        <summary className="min-h-11 cursor-pointer py-2">
          {t("Show all items")}
        </summary>
        <ul className="list-disc ps-5 text-muted-foreground">
          {signoff.items.map((i) => (
            <li key={i.key}>
              {t(i.text)}: {t(ANSWER[i.response])}
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}

function SignForm({ caseId, stage }: { caseId: string; stage: Stage }) {
  const t = useT();
  const { config } = useTheatre();
  const { items } = config.checklists.stages[stage];
  // Nothing is preselected and there is no "confirm all": each item is read.
  const [answers, setAnswers] = useState<
    Record<string, { response?: Answer; note: string }>
  >({});
  const sign = useWrite<void>(() => ({
    path: `cases/${caseId}/checklists/`,
    body: {
      stage,
      responses: items.map((i) => ({ key: i.key, ...answers[i.key] })),
    },
  }));
  const complete = items.every(({ key }) => {
    const answer = answers[key];
    return (
      answer?.response && (answer.response !== "not_done" || answer.note.trim())
    );
  });
  const update = (key: string, change: { response?: Answer; note?: string }) =>
    setAnswers((all) => ({
      ...all,
      [key]: { ...(all[key] ?? { note: "" }), ...change },
    }));
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (complete) sign.mutate();
      }}
    >
      {items.map((i) => (
        <fieldset key={i.key} className="flex flex-col gap-2 border-b pb-3">
          <legend className="text-sm font-medium">{t(i.text)}</legend>
          <div className="flex flex-wrap gap-x-4">
            {(i.critical
              ? (["confirmed"] as const)
              : (["confirmed", "not_done", "not_applicable"] as const)
            ).map((response) => (
              <label
                key={response}
                className="flex min-h-11 cursor-pointer items-center gap-2 text-sm"
              >
                <input
                  type={i.critical ? "checkbox" : "radio"}
                  name={`${stage}-${i.key}`}
                  className="size-5 accent-primary"
                  checked={answers[i.key]?.response === response}
                  onChange={(event) =>
                    update(i.key, {
                      response: event.target.checked ? response : undefined,
                    })
                  }
                />
                {t(ANSWER[response])}
              </label>
            ))}
          </div>
          {answers[i.key]?.response === "not_done" && (
            <Input
              aria-label={t("Why this was not done")}
              placeholder={t("Why this was not done")}
              maxLength={1000}
              value={answers[i.key].note}
              onChange={(event) => update(i.key, { note: event.target.value })}
            />
          )}
        </fieldset>
      ))}
      <Button
        type="submit"
        className="self-start"
        disabled={!complete || sign.isPending}
      >
        {t("Sign checklist")}
      </Button>
    </form>
  );
}
