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
import { ApiError, request, shiftsPath } from "@/lib/api";
import { formatDay } from "@/lib/format";
import type { Config, Placed } from "@/types";

const EmptyAuth = createContext<{ user?: { id?: string } } | null>(null);
const ShiftsContext = createContext<{
  facilityId: string;
  key: string[];
  config: Config;
} | null>(null);

/** English text is the key, so a missing translation still reads correctly. */
export function useT() {
  const { t } = useTranslation("care_shifts_fe");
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

export function ShiftsProvider({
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
    () => ["care_shifts", userId ?? "", facilityId],
    [userId, facilityId],
  );
  const config = useQuery({
    queryKey: [...key, "config"],
    queryFn: ({ signal }) =>
      request<Config>(shiftsPath(facilityId, "config/"), { signal }),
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
                t("You do not have access to the duty roster of this hospital."),
              )
            : config.error
        }
        retry={() => void config.refetch()}
      />
    );
  if (!value) return <Loading />;
  return (
    <ShiftsContext.Provider value={value}>{children}</ShiftsContext.Provider>
  );
}

export function useShifts() {
  const context = useContext(ShiftsContext);
  if (!context) throw new Error("useShifts needs a ShiftsProvider");
  return context;
}

export function useApi<T>(
  path: string,
  { enabled = true, refetchInterval }: { enabled?: boolean; refetchInterval?: number } = {},
) {
  const { key } = useShifts();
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
  const { key, facilityId } = useShifts();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: TBody) => {
      const { path, method = "POST", body: data = {} } = send(body);
      return request<TResult>(shiftsPath(facilityId, path), {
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

/** Says what happened after giving out shifts, including what was left out. */
export function usePlaced() {
  const t = useT();
  return useCallback(
    ({ added, skipped, short_rest }: Placed) => {
      const list = (items: { name: string; day: string }[]) =>
        items
          .slice(0, 5)
          .map((item) => `${item.name}, ${formatDay(item.day)}`)
          .join("; ") + (items.length > 5 ? "…" : "");
      if (added) toast.success(t("Shifts added: {{number}}", { number: added }));
      else if (!skipped.length) toast.info(t("Nothing new to add"));
      const away = skipped.filter((item) => item.why === "leave");
      const busy = skipped.filter((item) => item.why === "busy");
      if (away.length)
        toast.warning(t("Left out, on leave: {{list}}", { list: list(away) }));
      if (busy.length)
        toast.warning(
          t("Left out, already working then: {{list}}", { list: list(busy) }),
        );
      if (short_rest.length)
        toast.warning(
          t("Added, but with less than 8 hours of rest: {{list}}", {
            list: list(short_rest),
          }),
        );
    },
    [t],
  );
}
