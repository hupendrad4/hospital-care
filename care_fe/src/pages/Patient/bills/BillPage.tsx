import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, IndianRupee } from "lucide-react";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { MonetaryDisplay } from "@/components/ui/monetary-display";

import { RecordFallback, RecordPage } from "@/pages/Patient/records/RecordPage";
import billsApi, {
  type OnlinePayment,
  type PatientBillDetail,
} from "@/types/otp/billsApi";
import dayjs from "@/Utils/dayjs";
import mutate from "@/Utils/request/mutate";
import query from "@/Utils/request/query";

import { usePatientAuth } from "./usePatientAuth";

export default function PatientBillPage({ billId }: { billId: string }) {
  const { t } = useTranslation();
  const { phoneNumber, enabled, options } = usePatientAuth();
  const bill = useQuery({
    queryKey: ["patient_bill", phoneNumber, billId],
    queryFn: query(billsApi.getBill, {
      pathParams: { id: billId },
      ...options,
    }),
    enabled,
  });
  const data = bill.data;
  if (!data)
    return (
      <RecordPage title={t("my_bills")} fallback="/patient/bills">
        <RecordFallback
          isLoading={!bill.isError}
          error={bill.error}
          onRetry={() => bill.refetch()}
          errorTitle={t("could_not_load_bills")}
        />
      </RecordPage>
    );
  return (
    <RecordPage
      fallback="/patient/bills"
      header={
        <>
          <h1 className="text-xl font-bold md:text-2xl">{data.hospital}</h1>
          <p className="text-sm text-muted-foreground">
            {dayjs(data.date).format("D MMM YYYY")} · {data.number}
          </p>
        </>
      }
    >
      <Pay bill={data} />
      <ul className="divide-y rounded-xl border bg-card">
        {data.items.map((item, index) => (
          <li key={index} className="flex justify-between gap-3 p-4">
            <span>
              {item.title}
              {item.quantity !== 1 && (
                <span className="text-muted-foreground">
                  {" "}
                  × {item.quantity}
                </span>
              )}
            </span>
            <MonetaryDisplay amount={item.total} />
          </li>
        ))}
        <li className="flex justify-between gap-3 p-4 font-semibold">
          {t("total")}
          <MonetaryDisplay amount={data.total} />
        </li>
      </ul>
    </RecordPage>
  );
}

function Pay({ bill }: { bill: PatientBillDetail }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const { options } = usePatientAuth();
  const refresh = () =>
    Promise.all(
      ["patient_bill", "patient_bills"].map((key) =>
        client.invalidateQueries({ queryKey: [key] }),
      ),
    );
  const headers = options.headers;
  const pay = useMutation<OnlinePayment, Error, object>({
    mutationFn: mutate(billsApi.payBill, {
      pathParams: { id: bill.id },
      headers,
    }),
    onSuccess: (link) => {
      if (link.url) window.location.assign(link.url);
    },
    onError: () => void refresh(),
  });
  // The page people come back to after paying: ask until the answer is final.
  const waiting = bill.due > 0 && bill.payment?.status === "open";
  const { data: checked } = useQuery<OnlinePayment | null>({
    queryKey: ["patient_bill_check", bill.id, bill.payment?.id],
    queryFn: query(billsApi.checkBill, {
      pathParams: { id: bill.id },
      body: {},
      ...options,
      silent: true,
    }),
    enabled: waiting,
    refetchInterval: ({ state }) =>
      state.dataUpdateCount < 60 && state.data?.status !== "paid"
        ? 5000
        : false,
    retry: false,
  });
  const nowPaid = checked?.status === "paid";
  useEffect(() => {
    if (nowPaid) void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nowPaid]);

  if (bill.due <= 0)
    return (
      <p className="flex items-center gap-2 rounded-xl border border-green-300 bg-green-50 p-4 font-semibold text-green-900">
        <CircleCheck aria-hidden className="size-5" />
        {t("nothing_to_pay")}
      </p>
    );
  if (bill.insurance === "claimed")
    return (
      <section className="space-y-1 rounded-xl border border-blue-300 bg-blue-50 p-4 text-blue-950">
        <p className="font-semibold">{t("with_the_insurer")}</p>
        <p className="text-sm">{t("with_the_insurer_help")}</p>
      </section>
    );
  return (
    <section className="space-y-3 rounded-xl border bg-card p-4">
      {bill.insurance === "approval" && (
        <p className="rounded-md bg-blue-50 p-3 text-sm text-blue-950">
          {t("insurance_may_pay")}
        </p>
      )}
      <p>{t("still_to_pay")}</p>
      <MonetaryDisplay className="text-3xl font-bold" amount={bill.due} />
      {bill.online ? (
        <>
          <Button
            size="lg"
            className="w-full sm:w-auto"
            disabled={pay.isPending || pay.isSuccess}
            onClick={() => pay.mutate({})}
          >
            <IndianRupee aria-hidden />
            {t("pay_online")}
          </Button>
          <p className="text-sm text-muted-foreground">
            {waiting ? t("pay_online_waiting") : t("pay_online_help")}
          </p>
          {bill.is_test && (
            <p className="rounded-md bg-yellow-50 p-3 text-sm text-yellow-950">
              {t("pay_online_test")}
            </p>
          )}
        </>
      ) : (
        <p className="text-sm text-muted-foreground">{t("pay_at_hospital")}</p>
      )}
    </section>
  );
}
