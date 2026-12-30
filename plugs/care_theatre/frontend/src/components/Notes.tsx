import { useState } from "react";

import { Choice, Labelled, Section } from "@/components/Common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { formatDateTime, userName } from "@/lib/format";
import { NOTE_FIELDS, NOTE_STATUSES, NOTE_TITLE } from "@/lib/labels";
import { useT, useTheatre, useWrite } from "@/lib/theatre";
import type { Note, NoteContent, NoteKind, SurgeryCase } from "@/types";

export function NoteSection({
  item,
  kind,
}: {
  item: SurgeryCase;
  kind: NoteKind;
}) {
  const t = useT();
  const { config } = useTheatre();
  const [mode, setMode] = useState<"new" | "amend" | null>(null);
  const notes = item.notes.filter((note) => note.kind === kind);
  const primary = notes.find((note) => !note.amends);
  const canWrite = config.permissions.write_note;
  const canStart = canWrite && NOTE_STATUSES[kind].includes(item.status);
  const latest = notes.filter((note) => note.signed_at).at(-1);
  const hasDraft = notes.some((note) => !note.signed_at);
  const path = `cases/${item.id}/notes/`;
  return (
    <Section
      title={t(NOTE_TITLE[kind])}
      actions={
        !mode &&
        (!primary
          ? canStart && (
              <Button variant="outline" onClick={() => setMode("new")}>
                {t("Write note")}
              </Button>
            )
          : canWrite &&
            latest &&
            !hasDraft && (
              <Button variant="outline" onClick={() => setMode("amend")}>
                {t("Amend note")}
              </Button>
            ))
      }
    >
      {!primary && mode !== "new" && (
        <p className="text-sm text-muted-foreground">{t("Not written yet")}</p>
      )}
      {mode === "new" && (
        <Editor
          kind={kind}
          initial={{}}
          onCancel={() => setMode(null)}
          onDone={() => setMode(null)}
          send={(content) => ({ path, body: { kind, content } })}
        />
      )}
      {notes.map((note) => (
        // Remount on a new revision so the form never holds stale text.
        <NoteView
          key={`${note.id}-${note.revision}`}
          note={note}
          path={`${path}${note.id}/`}
        />
      ))}
      {mode === "amend" && latest && primary && (
        <Editor
          kind={kind}
          initial={latest.content}
          askReason
          onCancel={() => setMode(null)}
          onDone={() => setMode(null)}
          send={(content, reason) => ({
            path: `${path}${primary.id}/amend/`,
            body: { content, reason },
          })}
        />
      )}
    </Section>
  );
}

function NoteView({ note, path }: { note: Note; path: string }) {
  const t = useT();
  const { config } = useTheatre();
  const [editing, setEditing] = useState(false);
  const sign = useWrite<void>(() => ({
    path: `${path}sign/`,
    body: { revision: note.revision },
  }));
  const missing = config.required_to_sign[note.kind].filter(
    (key) => !note.content[key],
  );
  const fields = NOTE_FIELDS[note.kind];
  if (editing)
    return (
      <Editor
        kind={note.kind}
        initial={note.content}
        onCancel={() => setEditing(false)}
        onDone={() => setEditing(false)}
        send={(content) => ({
          path,
          method: "PUT",
          body: { revision: note.revision, content },
        })}
      />
    );
  return (
    <article className="flex flex-col gap-3 rounded-md border p-4 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        {note.amends && <Badge variant="orange">{t("Amendment")}</Badge>}
        {note.signed_at ? (
          <>
            <Badge variant="green">{t("Signed")}</Badge>
            <span>
              {userName(note.signed_by)}, {formatDateTime(note.signed_at)}
            </span>
          </>
        ) : (
          <>
            <Badge variant="neutral">{t("Draft, not signed")}</Badge>
            <span className="text-muted-foreground">
              {t("Last edited by")} {userName(note.updated_by)},{" "}
              {formatDateTime(note.modified_date)}
            </span>
          </>
        )}
      </div>
      {note.amendment_reason && (
        <p>
          <span className="font-semibold">{t("Reason for amendment")}:</span>{" "}
          {note.amendment_reason}
        </p>
      )}
      <dl className="flex flex-col gap-2">
        {fields
          .filter(({ key }) => note.content[key] || note.content[key] === 0)
          .map(({ key, text, options }) => (
            <div key={key}>
              <dt className="font-medium">{t(text)}</dt>
              <dd className="whitespace-pre-wrap text-muted-foreground">
                {options
                  ? t(options[String(note.content[key])])
                  : note.content[key]}
              </dd>
            </div>
          ))}
      </dl>
      {!note.signed_at && config.permissions.write_note && (
        <div className="flex flex-col gap-2">
          {missing.length > 0 && (
            <p>
              {t("Complete before signing")}:{" "}
              {fields
                .filter(({ key }) => missing.includes(key))
                .map(({ text }) => t(text))
                .join(", ")}
            </p>
          )}
          <p className="text-muted-foreground">
            {t("A signed note cannot be edited. Corrections are added as amendments.")}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              disabled={missing.length > 0 || sign.isPending}
              onClick={() => sign.mutate()}
            >
              {t("Sign note")}
            </Button>
            <Button variant="outline" onClick={() => setEditing(true)}>
              {t("Edit draft")}
            </Button>
          </div>
        </div>
      )}
    </article>
  );
}

function Editor({
  kind,
  initial,
  askReason = false,
  send,
  onCancel,
  onDone,
}: {
  kind: NoteKind;
  initial: NoteContent;
  askReason?: boolean;
  send: (
    content: NoteContent,
    reason: string,
  ) => { path: string; method?: string; body: unknown };
  onCancel: () => void;
  onDone: () => void;
}) {
  const t = useT();
  const [content, setContent] = useState<NoteContent>(initial);
  const [reason, setReason] = useState("");
  const save = useWrite<void>(() => send(content, reason.trim()), onDone);
  const set = (key: string, value: string | number | null) =>
    setContent((current) => ({ ...current, [key]: value }));
  return (
    <form
      className="flex flex-col gap-4 rounded-md border p-4"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      {askReason && (
        <Labelled text={t("Reason for amendment")}>
          {(id) => (
            <Input
              id={id}
              required
              maxLength={1000}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          )}
        </Labelled>
      )}
      {NOTE_FIELDS[kind].map((field) => (
        <Labelled key={field.key} text={t(field.text)}>
          {(id) =>
            field.options ? (
              <Choice
                id={id}
                value={String(content[field.key] ?? "")}
                onChange={(value) => set(field.key, value || null)}
                options={Object.fromEntries(
                  Object.entries(field.options).map(([k, v]) => [k, t(v)]),
                )}
                none={t("Not recorded")}
              />
            ) : field.type === "number" ? (
              <Input
                id={id}
                type="number"
                min={field.key === "asa_grade" ? 1 : 0}
                max={field.max}
                value={content[field.key] ?? ""}
                onChange={(e) =>
                  set(
                    field.key,
                    e.target.value === "" ? null : Number(e.target.value),
                  )
                }
              />
            ) : (
              <Textarea
                id={id}
                maxLength={10000}
                value={content[field.key] ?? ""}
                onChange={(e) => set(field.key, e.target.value)}
              />
            )
          }
        </Labelled>
      ))}
      <div className="flex flex-wrap gap-2">
        <Button
          type="submit"
          disabled={save.isPending || (askReason && !reason.trim())}
        >
          {t("Save draft")}
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          {t("Discard changes")}
        </Button>
      </div>
    </form>
  );
}
