import { useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";

import {
  Choice,
  ErrorState,
  Labelled,
  Loading,
  PageShell,
} from "@/components/Common";
import { Button } from "@/components/ui/button";
import { FieldGroup } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { carePath, theatrePath } from "@/lib/api";
import { userName } from "@/lib/format";
import { LATERALITY, PRIORITY, TEAM_ROLE } from "@/lib/labels";
import { useApi, useT, useTheatre, useWrite } from "@/lib/theatre";
import type { Page, SurgeryCase, User } from "@/types";

const names = (users: User[]) =>
  Object.fromEntries(users.map((user) => [user.id, userName(user)]));

export function EditCasePage({ caseId }: { caseId: string }) {
  const { facilityId } = useTheatre();
  const query = useApi<SurgeryCase>(theatrePath(facilityId, `cases/${caseId}/`));
  if (query.error) return <ErrorState error={query.error} />;
  if (!query.data) return <Loading />;
  return <CaseForm key={query.data.id} existing={query.data} />;
}

export function CaseForm({
  existing,
  encounterId,
}: {
  existing?: SurgeryCase;
  encounterId?: string;
}) {
  const t = useT();
  const navigate = useNavigate();
  const { facilityId } = useTheatre();
  const home = `/facility/${facilityId}/theatre`;
  const clinicians = useApi<{ results: User[] }>(
    theatrePath(facilityId, "clinicians/"),
  );
  const staff = useApi<Page<User>>(carePath(facilityId, "users/?limit=200"));
  const [form, setForm] = useState({
    procedure_name: existing?.procedure_name ?? "",
    laterality: existing?.laterality ?? "",
    priority: existing?.priority ?? "elective",
    indication: existing?.indication ?? "",
    surgeon: existing?.surgeon?.id ?? "",
    anaesthetist: existing?.anaesthetist?.id ?? "",
    team: (existing?.team ?? []).map((member) => ({
      user: member.user?.id ?? "",
      role: member.role,
    })),
  });
  // As first opened: a background refresh must not make an old form look current.
  const [opened] = useState(existing?.modified_date);
  const set = (change: Partial<typeof form>) =>
    setForm((current) => ({ ...current, ...change }));
  const setMember = (index: number, change: { user?: string; role?: string }) =>
    set({
      team: form.team.map((member, i) =>
        i === index ? { ...member, ...change } : member,
      ),
    });

  // Once the patient is ready the plan is fixed; only people can change.
  const locked =
    !!existing && !["requested", "scheduled"].includes(existing.status);
  const save = useWrite<void, SurgeryCase>(
    () => ({
      path: existing ? `cases/${existing.id}/` : "cases/",
      method: existing ? "PUT" : "POST",
      body: {
        ...form,
        ...(existing
          ? {
              procedure_code: existing.procedure_code,
              modified_date: opened,
            }
          : { encounter: encounterId }),
        anaesthetist: form.anaesthetist || null,
        team: form.team.filter((member) => member.user),
      },
    }),
    (result) => void navigate({ to: `${home}/cases/${result.id}` }),
  );
  const complete = form.procedure_name.trim() && form.laterality && form.surgeon;
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (complete) save.mutate();
  };
  const translate = (options: Record<string, string>) =>
    Object.fromEntries(Object.entries(options).map(([k, text]) => [k, t(text)]));
  const clinicianNames = names(clinicians.data?.results ?? []);
  const staffNames = names([
    ...(existing?.team.flatMap((member) => member.user ?? []) ?? []),
    ...(staff.data?.results ?? []),
  ]);

  return (
    <PageShell
      title={existing ? t("Edit surgery") : t("Request surgery")}
      back={
        existing
          ? { to: `${home}/cases/${existing.id}`, text: t("Back to case") }
          : { to: home, text: t("Theatre schedule") }
      }
    >
      {clinicians.error && <ErrorState error={clinicians.error} />}
      {staff.error && <ErrorState error={staff.error} />}
      <form onSubmit={submit} className="max-w-xl">
        <FieldGroup>
          {locked && (
            <p className="text-sm text-muted-foreground">
              {t("The operation is fixed once the patient is ready. Return the case to scheduled to change it.")}
            </p>
          )}
          <Labelled text={t("Planned operation")}>
            {(id) => (
              <Input
                id={id}
                required
                maxLength={255}
                disabled={locked}
                value={form.procedure_name}
                onChange={(e) => set({ procedure_name: e.target.value })}
              />
            )}
          </Labelled>
          <Labelled text={t("Side")}>
            {(id) => (
              <Choice
                id={id}
                disabled={locked}
                value={form.laterality}
                onChange={(laterality) => set({ laterality })}
                options={translate(LATERALITY)}
              />
            )}
          </Labelled>
          <Labelled text={t("Priority")}>
            {(id) => (
              <Choice
                id={id}
                disabled={locked}
                value={form.priority}
                onChange={(value) =>
                  set({ priority: value as typeof form.priority })
                }
                options={translate(PRIORITY)}
              />
            )}
          </Labelled>
          <Labelled text={t("Reason for surgery")}>
            {(id) => (
              <Textarea
                id={id}
                disabled={locked}
                value={form.indication}
                onChange={(e) => set({ indication: e.target.value })}
              />
            )}
          </Labelled>
          <Labelled text={t("Surgeon")}>
            {(id) => (
              <Choice
                id={id}
                disabled={locked}
                value={form.surgeon}
                onChange={(surgeon) =>
                  set({
                    surgeon,
                    ...(surgeon === form.anaesthetist && { anaesthetist: "" }),
                  })
                }
                options={clinicianNames}
              />
            )}
          </Labelled>
          <Labelled text={t("Anaesthetist")}>
            {(id) => (
              <Choice
                id={id}
                value={form.anaesthetist}
                onChange={(anaesthetist) => set({ anaesthetist })}
                options={names(
                  (clinicians.data?.results ?? []).filter(
                    (user) => user.id !== form.surgeon,
                  ),
                )}
                none={t("Not assigned")}
              />
            )}
          </Labelled>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-sm font-medium">
              {t("Theatre team")}
            </legend>
            {form.team.map((member, index) => (
              <div key={index} className="flex flex-wrap gap-2">
                <div className="min-w-48 flex-1">
                  <Choice
                    label={t("Team member")}
                    value={member.user}
                    onChange={(user) => setMember(index, { user })}
                    options={staffNames}
                  />
                </div>
                <div className="min-w-48 flex-1">
                  <Choice
                    label={t("Role")}
                    value={member.role}
                    onChange={(role) => setMember(index, { role })}
                    options={translate(TEAM_ROLE)}
                  />
                </div>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() =>
                    set({ team: form.team.filter((_, i) => i !== index) })
                  }
                >
                  {t("Remove")}
                </Button>
              </div>
            ))}
            <Button
              type="button"
              variant="outline"
              className="self-start"
              onClick={() =>
                set({ team: [...form.team, { user: "", role: "scrub_nurse" }] })
              }
            >
              {t("Add team member")}
            </Button>
          </fieldset>
          <Button
            type="submit"
            className="self-start"
            disabled={!complete || save.isPending}
          >
            {existing ? t("Save changes") : t("Request surgery")}
          </Button>
        </FieldGroup>
      </form>
    </PageShell>
  );
}
