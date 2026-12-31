import {
  Check,
  FileText,
  IndianRupee,
  Megaphone,
  MessageCircle,
  Undo2,
  UserCheck,
  UserX,
  Volume2,
} from "lucide-react";
import type { ReactNode } from "react";

import { linkButton } from "@/components/Common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatDay, formatTime } from "@/lib/format";
import { rupees } from "@/lib/money";
import { useOpd, useT } from "@/lib/opd";
import { whatsAppLink } from "@/lib/whatsapp";
import type { Doctor, Patient } from "@/types";

export type Step = "arrive" | "missed" | "call" | "call_again" | "done" | "back" | "left";

/** One patient, with one large button for what happens next. */
export function PatientCard({
  patient,
  doctor,
  busy,
  onStep,
  onPay,
}: {
  patient: Patient;
  doctor?: Doctor;
  busy: boolean;
  onStep: (step: Step, patient: Patient) => void;
  onPay: (patient: Patient) => void;
}) {
  const t = useT();
  const { config, facilityId } = useOpd();
  const { state, fee } = patient;
  const due = fee?.state === "due";
  const pay = config.take_fee && due && patient.booking;
  // Opens WhatsApp on this phone or computer with the text ready. A person sends it.
  const chat =
    state === "expected" && patient.time
      ? whatsAppLink(
          patient.phone,
          t("Your appointment at {{hospital}} with {{doctor}} is on {{day}} at {{time}}.", {
            hospital: config.hospital,
            doctor: doctor?.name ?? "",
            day: formatDay(patient.time),
            time: formatTime(patient.time),
            interpolation: { escapeValue: false },
          }),
        )
      : null;
  const act = (step: Step, icon: ReactNode, text: string, main = false) => (
    <Button
      size="xl"
      variant={main ? "default" : "outline"}
      className={main ? "w-full" : "grow px-3 text-sm"}
      disabled={busy}
      onClick={() => onStep(step, patient)}
    >
      {icon}
      {text}
    </Button>
  );
  return (
    <li className="flex flex-col gap-3 rounded-lg border-2 border-strong-border bg-background p-3">
      <div className="flex items-start gap-3">
        {patient.label && (
          <span className="shrink-0 rounded-md bg-primary-100 px-3 py-2 text-2xl leading-8 font-bold text-primary-900 dark:bg-primary-900 dark:text-primary-50">
            {patient.label}
          </span>
        )}
        <div className="min-w-0 grow">
          <p className="text-lg leading-6 font-bold wrap-anywhere">
            {patient.name ?? t("No name")}
          </p>
          <p className="text-base">
            {doctor?.name}
            {doctor?.room && ` · ${doctor.room}`}
          </p>
          <p className="text-sm text-muted-foreground">
            {patient.time && `${formatTime(patient.time)} · `}
            {patient.phone}
          </p>
        </div>
      </div>
      <div className="flex flex-wrap gap-2 empty:[display:none]">
        {patient.online && state === "expected" && (
          <Badge variant="secondary">{t("Booked online")}</Badge>
        )}
        {patient.again && state === "waiting" && (
          <Badge variant="secondary">{t("Doctor will see again")}</Badge>
        )}
        {fee?.state === "paid" && (
          <Badge variant="success">
            <Check aria-hidden />
            {t("Fee paid")}
          </Badge>
        )}
        {due && state !== "expected" && state !== "missed" && (
          <Badge variant="warning">{t("Fee not paid")}</Badge>
        )}
        {state === "missed" && (
          <Badge variant="destructive">{t("Did not come")}</Badge>
        )}
      </div>
      {pay && state !== "missed" && (
        <Button
          size="xl"
          variant={state === "expected" ? "default" : "outline"}
          className="w-full"
          disabled={busy}
          onClick={() => onPay(patient)}
        >
          <IndianRupee />
          {t("Take fee {{amount}}", { amount: rupees(fee.amount) })}
        </Button>
      )}
      {config.can_move && (
        <div className="flex flex-wrap gap-2 empty:[display:none]">
          {state === "expected" && (
            <>
              {/* With a fee to take, paying is what brings the patient into the queue. */}
              {!pay && act("arrive", <UserCheck />, t("Patient has come"), true)}
              {act("missed", <UserX />, t("Did not come"))}
              {chat && (
                <a
                  className={linkButton({
                    size: "xl",
                    variant: "outline",
                    className: "grow px-3 text-sm",
                  })}
                  href={chat}
                  target="_blank"
                  rel="noreferrer"
                >
                  <MessageCircle />
                  {t("WhatsApp")}
                </a>
              )}
            </>
          )}
          {state === "waiting" && (
            <>
              {act("call", <Megaphone />, t("Call patient"), true)}
              {act("left", <UserX />, t("Went away"))}
            </>
          )}
          {state === "with_doctor" && patient.token && (
            <>
              {act("done", <Check />, t("Done"), true)}
              {act("call_again", <Volume2 />, t("Call again"))}
              {act("back", <Undo2 />, t("Back to waiting"))}
              {patient.queue && patient.booking && (
                <a
                  className={linkButton({
                    size: "xl",
                    variant: "outline",
                    className: "grow px-3 text-sm",
                  })}
                  href={`/facility/${facilityId}/queue/${patient.queue}/token/${patient.token}`}
                >
                  <FileText />
                  {t("Patient file")}
                </a>
              )}
            </>
          )}
          {state === "done" && patient.token && act("back", <Undo2 />, t("Not finished"))}
          {state === "missed" && act("arrive", <UserCheck />, t("Has come now"))}
        </div>
      )}
    </li>
  );
}
