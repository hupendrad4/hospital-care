import { createFileRoute, useParams } from "@tanstack/react-router";

import { HospitalSetupPage } from "@/pages/Facility/settings/setup/HospitalSetupPage";

export const Route = createFileRoute(
  "/_app/facility/$facilityId/settings/setup",
)({
  component: RouteComponent,
  staticData: { crumb: "hospital_setup" },
});

function RouteComponent() {
  const { facilityId } = useParams({
    from: "/_app/facility/$facilityId/settings/setup",
  });
  return <HospitalSetupPage facilityId={facilityId} />;
}
