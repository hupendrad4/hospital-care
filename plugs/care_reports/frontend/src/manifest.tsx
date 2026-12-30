import { ChartColumn } from "lucide-react";

import { HospitalToday } from "@/components/HospitalToday";
import { ReportsProvider } from "@/lib/reports";
import { ReportsPage } from "@/pages/ReportsPage";

import "./styles.css";

const manifest = {
  plugin: "care_reports_fe",
  routes: {
    "/facility/:facilityId/reports": ({
      facilityId,
    }: Record<string, string>) => (
      <ReportsProvider facilityId={facilityId}>
        <ReportsPage />
      </ReportsProvider>
    ),
  },
  components: { FacilityOverviewTop: HospitalToday },
  // CARE prefixes this with /facility/<id>/ and cannot hide it by permission.
  navItems: [
    {
      id: "care_reports.reports",
      name: "Reports",
      url: "reports",
      anyPermission: ["can_view_hospital_report", "can_view_money_report", "can_view_stock_report"],
      icon: <ChartColumn />,
    },
  ],
};

export default manifest;
