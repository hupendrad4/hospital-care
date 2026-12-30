import { createFileRoute, useParams } from "@tanstack/react-router";

import PatientBillPage from "@/pages/Patient/bills/BillPage";

export const Route = createFileRoute("/_patient/patient/bills/$billId")({
  component: RouteComponent,
});

function RouteComponent() {
  const { billId } = useParams({ from: "/_patient/patient/bills/$billId" });
  return <PatientBillPage key={billId} billId={billId} />;
}
