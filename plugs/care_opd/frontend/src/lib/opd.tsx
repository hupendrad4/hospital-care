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
import { ApiError, request, opdPath } from "@/lib/api";
import type { Config } from "@/types";

const EmptyAuth = createContext<{ user?: { id?: string } } | null>(null);
const OpdContext = createContext<{
  facilityId: string;
  key: string[];
  config: Config;
} | null>(null);

/** English text is the key, so a missing translation still reads correctly. */
export function useT() {
  const { t } = useTranslation("care_opd_fe");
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

export function OpdProvider({
  facilityId,
  quiet,
  children,
}: {
  facilityId: string;
  /** Opened by itself, not by the person: then show nothing instead of an error. */
  quiet?: boolean;
  children: ReactNode;
}) {
  const t = useT();
  const userId = useContext(window.AuthUserContext ?? EmptyAuth)?.user?.id;
  // Keyed by user: shared workstations must not show the last user's data.
  const key = useMemo(
    () => ["care_opd", userId ?? "", facilityId],
    [userId, facilityId],
  );
  const config = useQuery({
    queryKey: [...key, "config"],
    queryFn: ({ signal }) =>
      request<Config>(opdPath(facilityId, "config/"), { signal }),
    meta: { persist: false },
    retry: false,
  });
  const value = useMemo(
    () => (config.data ? { facilityId, key, config: config.data } : null),
    [facilityId, key, config.data],
  );
  if (quiet && !value) return null;
  if (config.error)
    return (
      <ErrorState
        error={
          config.error instanceof ApiError && config.error.status === 403
            ? new Error(
                t("You do not have access to this page."),
              )
            : config.error
        }
        retry={() => void config.refetch()}
      />
    );
  if (!value) return <Loading />;
  return (
    <OpdContext.Provider value={value}>{children}</OpdContext.Provider>
  );
}

export function useOpd() {
  const context = useContext(OpdContext);
  if (!context) throw new Error("useOpd needs a OpdProvider");
  return context;
}

export function useApi<T>(
  path: string,
  { enabled = true, refetchInterval }: { enabled?: boolean; refetchInterval?: number } = {},
) {
  const { key } = useOpd();
  return useQuery({
    queryKey: [...key, path],
    queryFn: ({ signal }) => request<T>(path, { signal }),
    enabled,
    refetchInterval,
    meta: { persist: false },
  });
}

/** Writes, then refreshes every list: one step changes several lists. */
export function useWrite<TBody, TResult = unknown>(
  send: (body: TBody) => { path: string; method?: string; body?: unknown },
  onDone?: (result: TResult) => void,
) {
  const { key, facilityId } = useOpd();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: TBody) => {
      const { path, method = "POST", body: data = {} } = send(body);
      return request<TResult>(opdPath(facilityId, path), {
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
