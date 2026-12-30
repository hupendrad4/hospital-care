import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Lock } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

import PageHeadTitle from "@/components/Common/PageHeadTitle";
import { CardListSkeleton } from "@/components/Common/SkeletonLoading";
import ErrorPage from "@/components/ErrorPages/DefaultErrorPage";

import { useIsOff } from "@/features";
import dayjs from "@/Utils/dayjs";
import mutate from "@/Utils/request/mutate";
import query from "@/Utils/request/query";
import { HttpMethod, Type } from "@/Utils/request/types";

interface Plan {
  /** False: this hospital is not connected to a provider, so everything is on. */
  managed: boolean;
  package: "" | "clinic" | "small" | "big";
  checked_at: string | null;
  problem: string;
  parts: { key: string; on: boolean; asked: boolean }[];
}

const path = "/api/care_features/facility/{facilityId}/plan/";
const planApi = {
  get: { path, method: HttpMethod.GET, TRes: Type<Plan>() },
  ask: {
    path,
    method: HttpMethod.POST,
    TRes: Type<Plan>(),
    TBody: Type<{ part: string }>(),
  },
} as const;

/** What the hospital has. Its administrator can ask for more; the provider switches. */
export function PlanPage({ facilityId }: { facilityId: string }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  useIsOff();
  const queryKey = ["features_plan", facilityId];
  const { data, error } = useQuery({
    queryKey,
    queryFn: query(planApi.get, { pathParams: { facilityId }, silent: true }),
    refetchInterval: 60_000,
  });
  const ask = useMutation({
    mutationFn: mutate(planApi.ask, { pathParams: { facilityId } }),
    onSuccess: (plan: Plan) => client.setQueryData(queryKey, plan),
  });

  if (error && !data) return <ErrorPage error={error} />;
  return (
    <div className="mx-auto max-w-5xl space-y-6 pt-4 text-foreground">
      <PageHeadTitle title={t("plan_and_features")} />
      <div className="space-y-1">
        <h1 className="text-3xl leading-9 font-bold tracking-tight">
          {t("plan_and_features")}
        </h1>
        {data && (
          <p className="text-muted-foreground">
            {!data.managed
              ? t("plan_everything_on")
              : data.package
                ? t("plan_package", { name: t(`plan_package_${data.package}`) })
                : t("plan_provider_decides")}
          </p>
        )}
      </div>
      {!data ? (
        <CardListSkeleton count={4} />
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {data.parts.map((part) => (
            <li
              key={part.key}
              className="flex items-center justify-between gap-3 rounded-lg border bg-card p-4"
            >
              <div className="min-w-0">
                <p className="font-semibold">{t(`part__${part.key}`)}</p>
                <p className="text-sm text-muted-foreground">
                  {t(`part_about__${part.key}`)}
                </p>
              </div>
              {part.on ? (
                <Badge variant="green">
                  <Check aria-hidden="true" />
                  {t("part_on")}
                </Badge>
              ) : part.asked ? (
                <Badge variant="blue">{t("part_asked")}</Badge>
              ) : (
                <Button
                  variant="outline"
                  disabled={ask.isPending}
                  onClick={() => ask.mutate({ part: part.key })}
                  aria-label={`${t("part_ask")}: ${t(`part__${part.key}`)}`}
                >
                  <Lock aria-hidden="true" />
                  {t("part_ask")}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {data?.managed && (
        <p className="text-sm text-muted-foreground">
          {data.checked_at
            ? t("plan_checked", {
                time: dayjs(data.checked_at).format("D MMM, h:mm A"),
              })
            : t("plan_never_checked")}
          {data.problem && ` ${t("plan_problem")}`}
        </p>
      )}
    </div>
  );
}
