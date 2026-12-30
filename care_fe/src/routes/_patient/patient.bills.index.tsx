import { createFileRoute } from "@tanstack/react-router";

import PatientBills from "@/pages/Patient/bills";

export const Route = createFileRoute("/_patient/patient/bills/")({
  component: PatientBills,
});
