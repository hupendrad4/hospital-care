import { usePatientContext } from "@/hooks/usePatientUser";

import { silentUnlessSignedOut } from "@/Utils/patientToken";

export function usePatientAuth() {
  const { selectedPatient, tokenData } = usePatientContext();
  return {
    selectedPatient,
    phoneNumber: tokenData.phoneNumber,
    enabled: !!tokenData.token,
    options: {
      headers: { Authorization: `Bearer ${tokenData.token}` },
      silent: silentUnlessSignedOut,
    },
  };
}
