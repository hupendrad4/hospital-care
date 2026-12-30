import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  type ReactNode,
} from "react";
import { useTranslation } from "react-i18next";
import { insurancePath, request } from "./api/client";
import type { Permissions } from "./api/types";
import { LoadError, Loading } from "./components/Common";
import english from "./locale/en.json";

const NAMESPACE = "care_insurance_fe";
const NoAuth = createContext<{ user?: { id?: string } } | null>(null);

interface InsuranceContextValue {
  facilityId: string;
  queryKey: string[];
  can: Permissions;
}

const InsuranceContext = createContext<InsuranceContextValue | null>(null);

export function useInsurance() {
  const context = useContext(InsuranceContext);
  if (!context) throw new Error("Use this inside InsuranceProvider");
  return context;
}

/** English text is the key; other languages can add bundles under the namespace. */
export function useT() {
  const { t } = useTranslation(NAMESPACE);
  return useCallback(
    (key: string, values?: Record<string, unknown>) =>
      t(key, {
        defaultValue: key,
        nsSeparator: false,
        keySeparator: false,
        ...values,
      }) as string,
    [t],
  );
}

export function InsuranceProvider({
  facilityId,
  children,
}: {
  facilityId: string;
  children: ReactNode;
}) {
  const { i18n } = useTranslation();
  useMemo(() => {
    if (!i18n.hasResourceBundle("en", NAMESPACE))
      i18n.addResourceBundle("en", NAMESPACE, english, true, false);
  }, [i18n]);
  const auth = useContext(window.AuthUserContext ?? NoAuth);
  const userId = auth?.user?.id ?? "";
  const queryKey = useMemo(
    () => ["care_insurance", userId, facilityId],
    [userId, facilityId],
  );
  const config = useQuery({
    queryKey: [...queryKey, "config"],
    queryFn: ({ signal }) =>
      request<{ permissions: Permissions }>(
        insurancePath(facilityId, "config/"),
        { signal },
      ),
    meta: { persist: false },
  });
  const can = config.data?.permissions;
  const value = useMemo(
    () => can && { facilityId, queryKey, can },
    [facilityId, queryKey, can],
  );
  if (config.error)
    return <LoadError error={config.error} retry={() => config.refetch()} />;
  if (!value) return <Loading />;
  return (
    <InsuranceContext.Provider value={value}>
      {children}
    </InsuranceContext.Provider>
  );
}

/** Reads one of this facility's insurance endpoints. */
export function useInsuranceQuery<T>(path: string, enabled = true) {
  const { facilityId, queryKey } = useInsurance();
  return useQuery({
    queryKey: [...queryKey, path],
    queryFn: ({ signal }) =>
      request<T>(insurancePath(facilityId, path), { signal }),
    enabled,
    placeholderData: keepPreviousData,
    // Patient and money data must not be written to CARE's offline cache.
    meta: { persist: false },
  });
}

/** Writes, then refreshes every insurance screen. */
export function useInsuranceMutation<T = unknown>(path: string) {
  const { facilityId, queryKey } = useInsurance();
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ body, method }: { body: unknown; method?: string }) =>
      request<T>(insurancePath(facilityId, path), {
        method: method ?? "POST",
        body,
      }),
    onSuccess: () => client.invalidateQueries({ queryKey }),
  });
}
