import { CircleCheck, Printer, UserPlus } from "lucide-react";
import { useEffect, useEffectEvent, useState } from "react";
import { createPortal } from "react-dom";

import { ErrorState, Labelled, linkButton, Loading } from "@/components/Common";
import { PayFee } from "@/components/PayFee";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { opdPath } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useApi, useOpd, useT, useWrite } from "@/lib/opd";
import { busyFirst, phoneOf } from "@/lib/today";
import type { Doctor, Found, Given, Today } from "@/types";

type Who = { name: string; phone_number: string; partial_id: string };

/** Phone number, then the patient, then the doctor. One question at a time. */
export function GiveToken({
  known,
  onClose,
}: {
  /** Set on a patient's own page: then only the doctor is asked. */
  known?: Who;
  onClose: () => void;
}) {
  const t = useT();
  const [who, setWho] = useState<Who | undefined>(known);
  const [given, setGiven] = useState<(Given & { doctor: Doctor }) | null>(null);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        {given?.booking && given.due && who && !given.label ? (
          <PayFee
            bill={{
              booking: given.booking,
              amount: given.due,
              name: who.name,
              phone: who.phone_number,
              doctor: given.doctor.name,
            }}
            onDone={(label, paid) => setGiven({ ...given, label, paid })}
          />
        ) : given && who ? (
          <Slip given={given} name={who.name} onClose={onClose} />
        ) : who ? (
          <>
            <DialogHeader>
              <DialogTitle className="text-xl">{t("Which doctor?")}</DialogTitle>
              <DialogDescription className="text-base">{who.name}</DialogDescription>
            </DialogHeader>
            <ChooseDoctor who={who} onGiven={setGiven} />
          </>
        ) : (
          <>
            <DialogHeader>
              <DialogTitle className="text-xl">{t("Patient's phone number")}</DialogTitle>
              <DialogDescription className="text-base">
                {t("Type the 10 digits of the mobile number")}
              </DialogDescription>
            </DialogHeader>
            <FindPatient onFound={setWho} />
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

function FindPatient({ onFound }: { onFound: (who: Who) => void }) {
  const t = useT();
  const { facilityId } = useOpd();
  const [typed, setTyped] = useState("");
  const [found, setFound] = useState<{ phone: string; people: Found[] } | null>(null);
  const phone = phoneOf(typed);
  const find = useWrite<string, Found[]>((phone_number) => ({
    path: "walk_in/find/",
    body: { phone_number },
  }));
  return (
    <div className="flex flex-col gap-4">
      <form
        className="flex flex-col gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          if (phone)
            find.mutate(phone, { onSuccess: (people) => setFound({ phone, people }) });
        }}
      >
        <Labelled text={t("Phone number")}>
          {(id) => (
            <Input
              id={id}
              type="tel"
              inputMode="tel"
              autoComplete="off"
              autoFocus
              className="h-14 text-2xl md:text-2xl"
              value={typed}
              onChange={(event) => {
                setTyped(event.target.value);
                setFound(null);
              }}
            />
          )}
        </Labelled>
        {!found && (
          <Button size="xl" type="submit" disabled={!phone || find.isPending}>
            {t("Next")}
          </Button>
        )}
      </form>
      {found && (
        <>
          <p className="text-base font-semibold">
            {found.people.length
              ? t("Who has come?")
              : t("This phone number is new here.")}
          </p>
          {found.people.length > 0 && (
            <ul className="flex flex-col gap-2">
              {found.people.map((person) => (
                <li key={person.partial_id}>
                  <Button
                    size="xl"
                    variant="outline"
                    className="h-auto min-h-14 w-full justify-start py-2 text-left text-lg whitespace-normal"
                    onClick={() =>
                      onFound({
                        name: person.name,
                        phone_number: found.phone,
                        partial_id: person.partial_id,
                      })
                    }
                  >
                    {person.name}
                  </Button>
                </li>
              ))}
            </ul>
          )}
          <a
            className={linkButton({
              size: "xl",
              variant: found.people.length ? "outline" : "default",
            })}
            href={`/facility/${facilityId}/patient/create?${new URLSearchParams({ phone_number: found.phone })}`}
          >
            <UserPlus />
            {found.people.length ? t("Someone else: new patient") : t("Add new patient")}
          </a>
        </>
      )}
    </div>
  );
}

function ChooseDoctor({
  who,
  onGiven,
}: {
  who: Who;
  onGiven: (given: Given & { doctor: Doctor }) => void;
}) {
  const t = useT();
  const { facilityId } = useOpd();
  const today = useApi<Today>(opdPath(facilityId, "today/"));
  const give = useWrite<Doctor, Given>((doctor) => ({
    path: "walk_in/",
    body: {
      doctor: doctor.id,
      phone_number: who.phone_number,
      partial_id: who.partial_id,
      pay_first: true,
    },
  }));
  if (today.error)
    return <ErrorState error={today.error} retry={() => void today.refetch()} />;
  if (!today.data) return <Loading />;
  return (
    <ul className="flex flex-col gap-2">
      {busyFirst(today.data.doctors, today.data.patients).map((doctor) => (
        <li key={doctor.id}>
          <Button
            size="xl"
            variant="outline"
            className="h-auto min-h-14 w-full flex-wrap justify-between py-2 text-left text-lg whitespace-normal"
            disabled={give.isPending}
            onClick={() =>
              give.mutate(doctor, { onSuccess: (given) => onGiven({ ...given, doctor }) })
            }
          >
            <span>
              {doctor.name}
              {doctor.room && (
                <span className="block text-sm font-normal">{doctor.room}</span>
              )}
            </span>
            <span className="text-sm font-normal">
              {t("{{number}} waiting", { number: doctor.waiting })}
            </span>
          </Button>
        </li>
      ))}
    </ul>
  );
}

export function Slip({
  given,
  name,
  onClose,
}: {
  given: Given & { doctor: Pick<Doctor, "name" | "room"> };
  name: string;
  onClose: () => void;
}) {
  const t = useT();
  const [printing, setPrinting] = useState(false);
  return (
    <>
      <DialogHeader>
        <DialogTitle className="text-xl">{t("Token number")}</DialogTitle>
        <DialogDescription className="text-base">{name}</DialogDescription>
      </DialogHeader>
      <div className="flex flex-col items-center gap-1 py-2 text-center">
        <strong className="text-7xl text-primary">{given.label}</strong>
        <span className="text-xl font-semibold">{given.doctor.name}</span>
        <span className="text-lg">{given.doctor.room}</span>
      </div>
      {given.paid && (
        <p className="flex items-center justify-center gap-2 rounded-md bg-green-700 p-3 text-base font-bold text-white">
          <CircleCheck aria-hidden />
          {t("Fee paid. The patient is in the queue.")}
        </p>
      )}
      {given.fee && !given.paid && (
        <p className="rounded-md border-2 border-amber-300 bg-amber-50 p-3 text-base text-amber-950 dark:bg-amber-950 dark:text-amber-50">
          {t("The doctor's fee is not paid yet.")}
        </p>
      )}
      {!given.fee && (
        <p className="rounded-md border-2 border-amber-300 bg-amber-50 p-3 text-base text-amber-950 dark:bg-amber-950 dark:text-amber-50">
          {t("No doctor's fee was added. Add it to the bill if the patient must pay.")}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button size="xl" className="grow" onClick={onClose}>
          {t("Close")}
        </Button>
        <Button
          size="xl"
          variant="outline"
          className="grow"
          onClick={() => setPrinting(true)}
        >
          <Printer />
          {t("Print slip")}
        </Button>
      </div>
      {printing && (
        <PrintSlip given={given} name={name} onDone={() => setPrinting(false)} />
      )}
    </>
  );
}

function PrintSlip({
  given,
  name,
  onDone,
}: {
  given: Given & { doctor: Pick<Doctor, "name" | "room"> };
  name: string;
  onDone: () => void;
}) {
  const t = useT();
  const done = useEffectEvent(onDone);
  useEffect(() => {
    const finish = () => done();
    window.addEventListener("afterprint", finish);
    // After the browser has drawn the slip.
    const timer = window.setTimeout(() => window.print(), 100);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("afterprint", finish);
    };
  }, []);
  return createPortal(
    // CARE prints only what has this id.
    <div id="section-to-print" className="care-opd-print">
      <div className="flex max-w-xs flex-col items-center gap-1 text-center">
        <span>{t("Token number")}</span>
        <strong className="text-6xl">{given.label}</strong>
        <span className="text-lg font-semibold">{given.doctor.name}</span>
        <span>{given.doctor.room}</span>
        <span>{name}</span>
        <span className="text-sm">{formatDateTime(new Date())}</span>
      </div>
    </div>,
    document.body,
  );
}
