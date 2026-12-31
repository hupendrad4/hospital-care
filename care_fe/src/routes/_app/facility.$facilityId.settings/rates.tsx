import { createFileRoute, useParams } from "@tanstack/react-router";

import { RateListPage } from "@/pages/Facility/settings/rates/RateListPage";

export const Route = createFileRoute(
  "/_app/facility/$facilityId/settings/rates",
)({
  component: RouteComponent,
  staticData: { crumb: "rate_list" },
});

function RouteComponent() {
  const { facilityId } = useParams({
    from: "/_app/facility/$facilityId/settings/rates",
  });
  return <RateListPage facilityId={facilityId} />;
}
