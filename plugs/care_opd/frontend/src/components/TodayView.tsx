import { CalendarClock, CircleCheck, Hourglass, Stethoscope, Ticket } from "lucide-react";
import { useState } from "react";

import { Choice, ErrorState, Labelled, Loading } from "@/components/Common";
import { GiveToken, Slip } from "@/components/GiveToken";
import { PatientCard, type Step } from "@/components/PatientCard";
import { PayFee } from "@/components/PayFee";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { opdPath } from "@/lib/api";
import { useApi, useOpd, useT, useWrite } from "@/lib/opd";
import { busyFirst, LISTS, split } from "@/lib/today";
import type { Doctor, Patient, State, Today } from "@/types";

const ICONS = {
  with_doctor: Stethoscope,
  waiting: Hourglass,
  expected: CalendarClock,
  done: CircleCheck,
};
const SHOWN = 30;

export function TodayView() {
  const t = useT();
  const { config, facilityId } = useOpd();
  const [doctor, setDoctor] = useState(config.me ?? "");
  const [only, setOnly] = useState<State | null>(null);
  const [giving, setGiving] = useState(false);
  const [asking, setAsking] = useState<{ step: Step; patient: Patient } | null>(null);
  const [paying, setPaying] = useState<Patient | null>(null);
  const today = useApi<Today>(opdPath(facilityId, "today/"), { refetchInterval: 8_000 });
  const move = useWrite<{ step: Step; patient: Patient; finish?: boolean }>(
    ({ step, patient, finish }) => ({
      path:
        step === "arrive" || step === "missed"
          ? `bookings/${patient.booking}/${step}/`
          : `tokens/${patient.token}/${step}/`,
      body: step === "call" ? { finish_current: Boolean(finish) } : {},
    }),
    () => setAsking(null),
  );
  if (today.error && !today.data)
    return <ErrorState error={today.error} retry={() => void today.refetch()} />;
  if (!today.data) return <Loading />;

  const { doctors, patients } = today.data;
  const lists = split(patients, doctor);
  const names: Record<string, string> = {
    with_doctor: t("With doctor"),
    waiting: t("Waiting"),
    expected: t("Not come yet"),
    done: t("Finished"),
  };
  const empty: Record<string, string> = {
    with_doctor: t("No patient is with the doctor."),
    waiting: t("Nobody is waiting."),
    expected: t("No more bookings for today."),
    done: t("Nobody yet."),
  };
  const inside = (patient: Patient) =>
    patients.find((p) => p.doctor === patient.doctor && p.state === "with_doctor" && p.token);
  const onStep = (step: Step, patient: Patient) => {
    // Ask before what is hard to notice later: someone lost from the list.
    if (step === "missed" || step === "left" || (step === "call" && inside(patient)))
      setAsking({ step, patient });
    else move.mutate({ step, patient });
  };
  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-3">
        {config.can_move && (
          <Button size="xl" className="grow sm:grow-0" onClick={() => setGiving(true)}>
            <Ticket />
            {t("New token")}
          </Button>
        )}
        <div className="w-72 max-w-full grow sm:grow-0">
          <Labelled text={t("Doctor")}>
            {(id) => (
              <Choice
                id={id}
                value={doctor}
                onChange={setDoctor}
                none={t("All doctors")}
                options={Object.fromEntries(
                  busyFirst(doctors, patients).map((d) => [d.id, d.name]),
                )}
              />
            )}
          </Labelled>
        </div>
      </div>
      <div
        role="group"
        aria-label={t("Show")}
        className="grid grid-cols-[repeat(auto-fit,minmax(min(11rem,calc(50%-0.25rem)),1fr))] gap-2"
      >
        {LISTS.map((name) => {
          const Icon = ICONS[name as keyof typeof ICONS];
          return (
            <button
              key={name}
              type="button"
              aria-pressed={only === name}
              onClick={() => setOnly(only === name ? null : name)}
              className="flex items-center gap-3 rounded-lg border-2 border-strong-border bg-card p-3 text-left aria-pressed:border-primary aria-pressed:bg-primary-100 dark:aria-pressed:bg-primary-900"
            >
              <Icon aria-hidden className="size-7 shrink-0 text-primary" />
              <span>
                <b className="block text-3xl leading-8">{lists[name].length}</b>
                <span className="text-base font-semibold">{names[name]}</span>
              </span>
            </button>
          );
        })}
      </div>
      {today.error && (
        <p role="alert" className="text-base font-semibold text-destructive">
          {t("No connection. This list may be old.")}
        </p>
      )}
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,19rem),1fr))] items-start gap-4">
        {LISTS.filter((name) => (only ? name === only : name !== "done")).map((name) => (
          <section key={name} aria-label={names[name]} className="flex flex-col gap-2">
            <h2 className="text-lg leading-7 font-bold">
              {names[name]} ({lists[name].length})
            </h2>
            {lists[name].length ? (
              <ul className="flex flex-col gap-3">
                {lists[name].slice(0, SHOWN).map((patient) => (
                  <PatientCard
                    key={patient.token ?? patient.booking}
                    patient={patient}
                    doctor={doctors.find((d) => d.id === patient.doctor)}
                    busy={move.isPending}
                    onStep={onStep}
                    onPay={setPaying}
                  />
                ))}
              </ul>
            ) : (
              <p className="rounded-lg border-2 border-dashed border-strong-border p-4 text-base text-muted-foreground">
                {empty[name]}
              </p>
            )}
            {lists[name].length > SHOWN && (
              <p className="text-base">
                {t("And {{number}} more. Choose a doctor to see them.", {
                  number: lists[name].length - SHOWN,
                })}
              </p>
            )}
          </section>
        ))}
      </div>
      {giving && <GiveToken onClose={() => setGiving(false)} />}
      {paying && (
        <TakeFee
          patient={paying}
          doctor={doctors.find((d) => d.id === paying.doctor)}
          onClose={() => setPaying(null)}
        />
      )}
      {asking && (
        <Ask
          {...asking}
          inside={inside(asking.patient)}
          busy={move.isPending}
          onYes={() => move.mutate({ ...asking, finish: true })}
          onNo={() => setAsking(null)}
        />
      )}
    </>
  );
}

/** Who had booked, or joined the queue without paying. */
function TakeFee({
  patient,
  doctor,
  onClose,
}: {
  patient: Patient;
  doctor?: Doctor;
  onClose: () => void;
}) {
  const [done, setDone] = useState<{ label: string | null; paid: boolean } | null>(null);
  const name = patient.name ?? "";
  const place = { name: doctor?.name ?? "", room: doctor?.room ?? null };
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        {done ? (
          <Slip given={{ ...done, fee: true, doctor: place }} name={name} onClose={onClose} />
        ) : (
          <PayFee
            bill={{
              booking: patient.booking ?? "",
              amount: patient.fee?.amount ?? 0,
              name,
              phone: patient.phone,
              doctor: place.name,
              inQueue: Boolean(patient.token),
            }}
            onDone={(label, paid) => setDone({ label, paid })}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}

function Ask({
  step,
  patient,
  inside,
  busy,
  onYes,
  onNo,
}: {
  step: Step;
  patient: Patient;
  inside?: Patient;
  busy: boolean;
  onYes: () => void;
  onNo: () => void;
}) {
  const t = useT();
  const name = (p?: Patient) => [p?.label, p?.name].filter(Boolean).join(" ");
  const call = step === "call";
  return (
    <Dialog open onOpenChange={(open) => !open && onNo()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="text-xl">
            {call ? t("Has the doctor finished?") : name(patient)}
          </DialogTitle>
          <DialogDescription className="text-base">
            {call
              ? t("{{name}} is still with the doctor.", { name: name(inside) })
              : step === "missed"
                ? t("This patient did not come today?")
                : t("This patient went away without seeing the doctor?")}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button size="xl" variant="outline" onClick={onNo}>
            {t("No")}
          </Button>
          <Button size="xl" disabled={busy} onClick={onYes}>
            {call ? t("Yes, call {{name}}", { name: patient.label }) : t("Yes")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
