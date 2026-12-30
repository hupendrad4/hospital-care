import { useMutation } from "@tanstack/react-query";
import {
  Ambulance,
  BookOpen,
  CalendarClock,
  ConciergeBell,
  Droplet,
  FlaskConical,
  HeartPulse,
  IndianRupee,
  type LucideIcon,
  Package,
  Pill,
  ShieldCheck,
  Stethoscope,
  UserCog,
  UserRound,
  Utensils,
  Wallet,
} from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";

import { AuthCard } from "@/components/Auth/AuthCard";
import { clearSessionCaches } from "@/components/Auth/clearSessionCaches";

import { useAuthContext } from "@/hooks/useAuthUser";

import mutate from "@/Utils/request/mutate";
import type {
  DemoPatientLoginResponse,
  DemoStaffRole,
} from "@/types/auth/auth";
import authApi from "@/types/auth/authApi";

const ROLES: [DemoStaffRole, LucideIcon][] = [
  ["admin", UserCog],
  ["doctor", Stethoscope],
  ["nurse", HeartPulse],
  ["reception", ConciergeBell],
  ["billing", IndianRupee],
  ["pharmacy", Pill],
  ["lab", FlaskConical],
  ["store", Package],
  ["accounts", BookOpen],
  ["payroll", Wallet],
  ["insurance", ShieldCheck],
  ["kitchen", Utensils],
  ["ambulance", Ambulance],
  ["blood_bank", Droplet],
  ["duty", CalendarClock],
];

/** Demo sites only: opens the app as one of the made-up staff, by role. */
export function DemoStaffRoles() {
  const { t } = useTranslation();
  const { signIn, isAuthenticating } = useAuthContext();
  const [chosen, setChosen] = useState<DemoStaffRole>();

  const open = async (role: DemoStaffRole) => {
    setChosen(role);
    clearSessionCaches();
    // A failure is already shown as a message by the shared request code.
    await signIn({ demo_role: role }).catch(() => undefined);
  };

  return (
    <section
      aria-labelledby="demo-roles-title"
      className="grid gap-3 rounded-lg border border-border bg-muted p-4"
    >
      <div>
        <h2 id="demo-roles-title" className="text-lg font-semibold">
          {t("demo_choose_role")}
        </h2>
        <p className="text-sm text-muted-foreground">
          {t("demo_choose_role_help")}
        </p>
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {ROLES.map(([role, Icon]) => (
          <Button
            key={role}
            type="button"
            variant="outline"
            className="h-auto min-h-11 justify-start px-2.5 text-left text-sm tracking-normal whitespace-normal"
            disabled={isAuthenticating}
            onClick={() => open(role)}
          >
            {isAuthenticating && chosen === role ? (
              <Spinner data-icon="inline-start" aria-hidden="true" />
            ) : (
              <Icon data-icon="inline-start" aria-hidden="true" />
            )}
            {t(`demo_role_${role}`)}
          </Button>
        ))}
      </div>
    </section>
  );
}

/** Demo sites only: stands in for the SMS code, which a demo cannot send. */
export function DemoPatient({ redirectTo }: { redirectTo: string }) {
  const { t } = useTranslation();
  const { patientLogin } = useAuthContext();
  const { mutate: open, isPending } = useMutation({
    mutationFn: mutate(authApi.demoPatientLogin),
    onSuccess: ({ access, phone_number }: DemoPatientLoginResponse) =>
      patientLogin(
        {
          token: access,
          phoneNumber: phone_number,
          createdAt: new Date().toISOString(),
        },
        redirectTo,
      ),
  });

  return (
    <AuthCard
      title={t("patient_sign_in")}
      description={t("demo_patient_description")}
    >
      <div className="grid gap-4">
        <Button
          type="button"
          size="lg"
          disabled={isPending}
          onClick={() => open({ demo_role: "patient" })}
        >
          {isPending ? (
            <Spinner data-icon="inline-start" aria-hidden="true" />
          ) : (
            <UserRound data-icon="inline-start" aria-hidden="true" />
          )}
          {t("demo_patient_open")}
        </Button>
        <p className="text-sm text-muted-foreground">
          {t("demo_patient_note")}
        </p>
      </div>
    </AuthCard>
  );
}
