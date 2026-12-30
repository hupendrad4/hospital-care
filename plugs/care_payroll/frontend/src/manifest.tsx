import { Wallet } from "lucide-react";

import { PayrollProvider } from "@/lib/payroll";
import { PayrollPage } from "@/pages/PayrollPage";

import "./styles.css";

const manifest = {
  plugin: "care_payroll_fe",
  routes: {
    "/facility/:facilityId/payroll": ({ facilityId }: Record<string, string>) => (
      <PayrollProvider facilityId={facilityId}>
        <PayrollPage />
      </PayrollProvider>
    ),
  },
  // CARE prefixes this with /facility/<id>/. Shown to all staff: everyone has their own page.
  navItems: [
    {
      id: "care_payroll.main",
      name: "Attendance and pay",
      url: "payroll",
      icon: <Wallet />,
    },
  ],
};

export default manifest;
