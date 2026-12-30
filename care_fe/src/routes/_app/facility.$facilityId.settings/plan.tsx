import { createFileRoute, useParams } from "@tanstack/react-router";

import { PlanPage } from "@/pages/Facility/settings/plan/PlanPage";

export const Route = createFileRoute(
  "/_app/facility/$facilityId/settings/plan",
)({
  component: RouteComponent,
  staticData: { crumb: "plan_and_features" },
});

function RouteComponent() {
  const { facilityId } = useParams({
    from: "/_app/facility/$facilityId/settings/plan",
  });
  return <PlanPage facilityId={facilityId} />;
}
