import { createFileRoute } from "@tanstack/react-router";

import { PartGuard } from "@/components/Common/PartGuard";

import { requirePatient } from "@/lib/router/auth";

/**
 * Patient portal (OTP sign-in). Signed-out users go to the sign-in; staff
 * users get a not-found page, as before.
 */
export const Route = createFileRoute("/_patient")({
  component: PartGuard,
  beforeLoad: requirePatient,
});
