import { useQuery } from "@tanstack/react-query";
import { TriangleAlertIcon } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

import query from "@/Utils/request/query";
import allergyIntoleranceApi from "@/types/emr/allergyIntolerance/allergyIntoleranceApi";

/**
 * Names the patient's active allergies where medicines are billed or dispensed.
 *
 * If they cannot be loaded it says so, so that a missing list is never read as
 * "no allergies".
 */
export function PatientAllergyAlert({
  patientId,
  encounterId,
}: {
  patientId: string;
  encounterId: string;
}) {
  const { t } = useTranslation();

  const { data, isError } = useQuery({
    queryKey: ["patient-allergy-alert", patientId, encounterId],
    queryFn: query.paginated(allergyIntoleranceApi.getAllergy, {
      pathParams: { patientId },
      // The visit is what lets a pharmacist read the patient's allergies
      queryParams: {
        clinical_status: "active",
        dispensing_encounter: encounterId,
      },
      silent: true,
    }),
  });

  if (isError) {
    return (
      <Alert variant="warning">
        <TriangleAlertIcon aria-hidden="true" />
        <AlertTitle>{t("allergies_could_not_be_loaded")}</AlertTitle>
        <AlertDescription>
          {t("allergies_could_not_be_loaded_description")}
        </AlertDescription>
      </Alert>
    );
  }

  const allergies = (data?.results ?? []).filter(
    ({ verification_status }) =>
      !["entered_in_error", "refuted"].includes(verification_status),
  );
  if (allergies.length === 0) return null;

  return (
    <Alert variant="destructive" className="border-destructive">
      <TriangleAlertIcon aria-hidden="true" />
      <AlertTitle>{t("patient_has_allergies")}</AlertTitle>
      <AlertDescription>
        <ul className="list-inside list-disc">
          {allergies.map(({ id, code, criticality }) => (
            <li key={id}>
              <span className="font-semibold">{code.display}</span>
              {criticality === "high" && ` (${t("high_criticality")})`}
            </li>
          ))}
        </ul>
      </AlertDescription>
    </Alert>
  );
}
