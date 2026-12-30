import { Link } from "@tanstack/react-router";
import { ShieldCheck } from "lucide-react";
import { lazy, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { InsuranceProvider, useT } from "./context";
import { ClaimPage } from "./features/ClaimPage";
import { ClaimsPage } from "./features/ClaimsPage";
import { PatientPage } from "./features/PatientPage";
import { PayersPage } from "./features/PayersPage";
import { EncounterInsurance, PreAuthPage } from "./features/PreAuthPage";
import { PreAuthsPage } from "./features/PreAuthsPage";
import { RequestPage, RequestsPage } from "./features/RequestsPage";
import "./styles.css";

type Params = Record<string, string>;

/** `key` stops one facility's or record's page state leaking into the next. */
const page = (render: (params: Params) => ReactNode) => (params: Params) => (
  <InsuranceProvider
    key={Object.values(params).join("/")}
    facilityId={params.facilityId}
  >
    {render(params)}
  </InsuranceProvider>
);

function PatientInsuranceButton({
  patient,
  facilityId,
  className,
}: {
  patient: { id: string };
  facilityId?: string;
  className?: string;
}) {
  const t = useT();
  if (!facilityId) return null;
  return (
    <Button asChild variant="outline" className={className}>
      <Link to={`/facility/${facilityId}/insurance/patients/${patient.id}`}>
        <ShieldCheck aria-hidden />
        {t("Insurance")}
      </Link>
    </Button>
  );
}

function EncounterTab({
  encounter,
  patient,
}: {
  encounter: { id: string; facility: { id: string } };
  patient: { id: string };
}) {
  return (
    <InsuranceProvider key={encounter.id} facilityId={encounter.facility.id}>
      <EncounterInsurance encounterId={encounter.id} patientId={patient.id} />
    </InsuranceProvider>
  );
}

const root = "/facility/:facilityId/insurance";

const manifest = {
  plugin: "care_insurance_fe",
  routes: {
    [root]: page(() => <ClaimsPage />),
    [`${root}/claims/:claimId`]: page(({ claimId }) => (
      <ClaimPage claimId={claimId} />
    )),
    [`${root}/preauthorizations`]: page(() => <PreAuthsPage />),
    [`${root}/preauthorizations/:preauthId`]: page(({ preauthId }) => (
      <PreAuthPage preauthId={preauthId} />
    )),
    [`${root}/requests`]: page(() => <RequestsPage />),
    [`${root}/requests/:requestId`]: page(({ requestId }) => (
      <RequestPage requestId={requestId} />
    )),
    [`${root}/payers`]: page(() => <PayersPage />),
    [`${root}/patients/:patientId`]: page(({ patientId }) => (
      <PatientPage patientId={patientId} />
    )),
  },
  navItems: [
    {
      name: "Insurance",
      url: "insurance",
      anyPermission: ["can_read_insurance"],
      icon: <ShieldCheck aria-hidden />,
    },
  ],
  encounterTabs: {
    insurance: lazy(() => Promise.resolve({ default: EncounterTab })),
  },
  components: {
    PatientHomeActions: lazy(() =>
      Promise.resolve({ default: PatientInsuranceButton }),
    ),
  },
};

export default manifest;
