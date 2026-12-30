import { Copy, Pencil, Plus, RefreshCw, Trash2, Tv } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Choice, ErrorState, Labelled, linkButton, Loading, Section } from "@/components/Common";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { opdPath } from "@/lib/api";
import { useApi, useOpd, useT, useWrite } from "@/lib/opd";
import type { Doctor, Screen, Today } from "@/types";

type Draft = Omit<Screen, "id" | "path"> & { id?: string };
const LANGUAGES = { en: "English", hi: "हिन्दी (Hindi)", mr: "मराठी (Marathi)" };
const NEW: Draft = {
  name: "",
  doctors: [],
  show_names: false,
  speak: true,
  language: "hi",
};
const address = (screen: Screen) =>
  new URL(screen.path, window.CARE_API_URL || window.location.origin).href;

export function ScreensView() {
  const t = useT();
  const { facilityId } = useOpd();
  const screens = useApi<Screen[]>(opdPath(facilityId, "screens/"));
  const today = useApi<Today>(opdPath(facilityId, "today/"));
  const [draft, setDraft] = useState<Draft | null>(null);
  const [asking, setAsking] = useState<{ screen: Screen; act: "delete" | "link" } | null>(
    null,
  );
  const change = useWrite<{ screen: Screen; act: "delete" | "link" }>(
    ({ screen, act }) =>
      act === "delete"
        ? { path: `screens/${screen.id}/`, method: "DELETE" }
        : { path: `screens/${screen.id}/new_link/` },
    () => setAsking(null),
  );
  const error = screens.error ?? today.error;
  if (error) return <ErrorState error={error} retry={() => void screens.refetch()} />;
  if (!screens.data || !today.data) return <Loading />;
  const { doctors } = today.data;
  return (
    <>
      <Section
        title={t("TV screens")}
        actions={
          <Button size="lg" onClick={() => setDraft(NEW)}>
            <Plus />
            {t("Add screen")}
          </Button>
        }
      >
        <p className="text-base">
          {t(
            "Open the link in the browser of the TV, or of a tablet or old phone. It needs no password, so give the link only to hospital staff.",
          )}
        </p>
        <ul className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,20rem),1fr))] gap-3">
          {screens.data.map((screen) => (
            <li
              key={screen.id}
              className="flex flex-col gap-3 rounded-lg border-2 border-strong-border bg-card p-4"
            >
              <div>
                <h3 className="text-lg leading-7 font-bold">{screen.name}</h3>
                <p className="text-base">
                  {screen.doctors.length
                    ? doctors
                        .filter((d) => screen.doctors.includes(d.id))
                        .map((d) => d.name)
                        .join(", ")
                    : t("Every doctor with patients today")}
                </p>
                <p className="text-base text-muted-foreground">
                  {[
                    LANGUAGES[screen.language],
                    screen.speak ? t("With voice") : t("Without voice"),
                    screen.show_names ? t("Shows short names") : t("Shows numbers only"),
                  ].join(" · ")}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <a
                  className={linkButton({ size: "lg" })}
                  href={address(screen)}
                  target="_blank"
                  rel="noreferrer"
                >
                  <Tv />
                  {t("Open screen")}
                </a>
                <Button
                  size="lg"
                  variant="outline"
                  onClick={() =>
                    navigator.clipboard.writeText(address(screen)).then(
                      () => toast.success(t("Link copied")),
                      () => toast.error(t("Could not copy the link")),
                    )
                  }
                >
                  <Copy />
                  {t("Copy link")}
                </Button>
                <Button size="lg" variant="outline" onClick={() => setDraft(screen)}>
                  <Pencil />
                  {t("Change")}
                </Button>
                <Button
                  size="lg"
                  variant="outline"
                  onClick={() => setAsking({ screen, act: "link" })}
                >
                  <RefreshCw />
                  {t("New link")}
                </Button>
                <Button
                  size="lg"
                  variant="outline"
                  onClick={() => setAsking({ screen, act: "delete" })}
                >
                  <Trash2 />
                  {t("Delete")}
                </Button>
              </div>
            </li>
          ))}
        </ul>
      </Section>
      <Section title={t("Doctors' rooms")}>
        <p className="text-base">
          {t("The screen shows this, so that patients know where to go.")}
        </p>
        <ul className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,20rem),1fr))] gap-3">
          {doctors.map((doctor) => (
            <Room key={`${doctor.id}${doctor.room}`} doctor={doctor} />
          ))}
        </ul>
      </Section>
      {draft && (
        <ScreenForm start={draft} doctors={doctors} onClose={() => setDraft(null)} />
      )}
      {asking && (
        <Dialog open onOpenChange={(open) => !open && setAsking(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle className="text-xl">
                {asking.act === "delete" ? t("Delete this screen?") : t("Make a new link?")}
              </DialogTitle>
              <DialogDescription className="text-base">
                {t("{{name}}: the old link stops working at once.", {
                  name: asking.screen.name,
                })}
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button size="xl" variant="outline" onClick={() => setAsking(null)}>
                {t("No")}
              </Button>
              <Button
                size="xl"
                disabled={change.isPending}
                onClick={() => change.mutate(asking)}
              >
                {t("Yes")}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}

function Room({ doctor }: { doctor: Doctor }) {
  const t = useT();
  const [name, setName] = useState(doctor.room ?? "");
  const save = useWrite<string>(
    (name) => ({ path: `doctors/${doctor.id}/room/`, body: { name } }),
    () => toast.success(t("Saved")),
  );
  return (
    <li className="rounded-lg border-2 border-strong-border bg-card p-3">
      <form
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate(name);
        }}
      >
        <Labelled text={doctor.name}>
          {(id) => (
            <Input
              id={id}
              maxLength={60}
              placeholder={t("Such as Room 2")}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          )}
        </Labelled>
        <Button
          type="submit"
          variant="outline"
          disabled={!name.trim() || name.trim() === doctor.room || save.isPending}
        >
          {t("Save")}
        </Button>
      </form>
    </li>
  );
}

function ScreenForm({
  start,
  doctors,
  onClose,
}: {
  start: Draft;
  doctors: Doctor[];
  onClose: () => void;
}) {
  const t = useT();
  const [draft, setDraft] = useState(start);
  const save = useWrite<Draft>(
    ({ id, name, doctors, show_names, speak, language }) => ({
      path: id ? `screens/${id}/` : "screens/",
      method: id ? "PUT" : "POST",
      body: { name, doctors, show_names, speak, language },
    }),
    onClose,
  );
  const tick = (text: string, checked: boolean, onChange: (value: boolean) => void) => (
    <label key={text} className="flex min-h-11 items-center gap-3 text-base">
      <input
        type="checkbox"
        className="size-6 shrink-0 accent-primary"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      {text}
    </label>
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate(draft);
          }}
        >
          <DialogHeader>
            <DialogTitle className="text-xl">{t("TV screen")}</DialogTitle>
            <DialogDescription className="text-base">
              {t("What the waiting room should see")}
            </DialogDescription>
          </DialogHeader>
          <Labelled text={t("Name of the screen")}>
            {(id) => (
              <Input
                id={id}
                required
                maxLength={60}
                placeholder={t("Such as Ground floor")}
                value={draft.name}
                onChange={(event) => setDraft({ ...draft, name: event.target.value })}
              />
            )}
          </Labelled>
          <Labelled text={t("Language")}>
            {(id) => (
              <Choice
                id={id}
                value={draft.language}
                options={LANGUAGES}
                onChange={(language) =>
                  setDraft({ ...draft, language: language as Draft["language"] })
                }
              />
            )}
          </Labelled>
          <div>
            {tick(t("Speak the token number"), draft.speak, (speak) =>
              setDraft({ ...draft, speak }),
            )}
            {tick(
              t("Show the patient's short name, such as Asha M."),
              draft.show_names,
              (show_names) => setDraft({ ...draft, show_names }),
            )}
          </div>
          <fieldset>
            <legend className="text-base font-semibold">
              {t("Doctors. Tick none to show every doctor with patients today.")}
            </legend>
            {doctors.map((doctor) =>
              tick(doctor.name, draft.doctors.includes(doctor.id), (on) =>
                setDraft({
                  ...draft,
                  doctors: on
                    ? [...draft.doctors, doctor.id]
                    : draft.doctors.filter((id) => id !== doctor.id),
                }),
              ),
            )}
          </fieldset>
          <DialogFooter>
            <Button size="xl" type="button" variant="outline" onClick={onClose}>
              {t("Cancel")}
            </Button>
            <Button size="xl" type="submit" disabled={save.isPending}>
              {t("Save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
