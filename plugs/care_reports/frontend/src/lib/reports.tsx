import {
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
import { toast } from "sonner";

import { ErrorState, Loading } from "@/components/Common";
import { ApiError, request, reportsPath } from "@/lib/api";
import type { Config } from "@/types";

const EmptyAuth = createContext<{ user?: { id?: string } } | null>(null);
const ReportsContext = createContext<{
  facilityId: string;
  key: string[];
  config: Config;
} | null>(null);

/** English text is the key, so a missing translation still reads correctly. */
export function useT() {
  const { t } = useTranslation("care_reports_fe");
  return useCallback(
    (text: string, values?: Record<string, unknown>) =>
      t(text, {
        defaultValue: text,
        nsSeparator: false,
        keySeparator: false,
        ...values,
      }) as string,
    [t],
  );
}

export function ReportsProvider({
  facilityId,
  children,
}: {
  facilityId: string;
  children: ReactNode;
}) {
  const t = useT();
  const userId = useContext(window.AuthUserContext ?? EmptyAuth)?.user?.id;
  // Keyed by user: shared workstations must not show the last user's data.
  const key = useMemo(
    () => ["care_reports", userId ?? "", facilityId],
    [userId, facilityId],
  );
  const config = useQuery({
    queryKey: [...key, "config"],
    queryFn: ({ signal }) =>
      request<Config>(reportsPath(facilityId, "config/"), { signal }),
    meta: { persist: false },
    retry: false,
  });
  const value = useMemo(
    () => (config.data ? { facilityId, key, config: config.data } : null),
    [facilityId, key, config.data],
  );
  if (config.error)
    return (
      <ErrorState
        error={
          config.error instanceof ApiError && config.error.status === 403
            ? new Error(
                t("You do not have access to the reports of this hospital."),
              )
            : config.error
        }
        retry={() => void config.refetch()}
      />
    );
  if (!value) return <Loading />;
  return (
    <ReportsContext.Provider value={value}>{children}</ReportsContext.Provider>
  );
}

export function useReports() {
  const context = useContext(ReportsContext);
  if (!context) throw new Error("useReports needs a ReportsProvider");
  return context;
}

export function useApi<T>(
  path: string,
  { enabled = true, refetchInterval }: { enabled?: boolean; refetchInterval?: number } = {},
) {
  const { key } = useReports();
  return useQuery({
    queryKey: [...key, path],
    queryFn: ({ signal }) => request<T>(path, { signal }),
    enabled,
    refetchInterval,
    meta: { persist: false },
  });
}

/** Writes, then refreshes every report: one step changes several lists. */
export function useWrite<TBody, TResult = unknown>(
  send: (body: TBody) => { path: string; method?: string; body?: unknown },
  onDone?: (result: TResult) => void,
) {
  const { key, facilityId } = useReports();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: TBody) => {
      const { path, method = "POST", body: data = {} } = send(body);
      return request<TResult>(reportsPath(facilityId, path), {
        method,
        body: data,
      });
    },
    onSuccess: async (result) => {
      await client.invalidateQueries({ queryKey: key });
      onDone?.(result);
    },
    onError: (error) => {
      toast.error(error.message);
      // A 409 means what is on screen is out of date.
      if (error instanceof ApiError && error.status === 409)
        void client.invalidateQueries({ queryKey: key });
    },
  });
}
