import { useQuery } from "@tanstack/react-query";
import { ChevronRight, ReceiptText } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { MonetaryDisplay } from "@/components/ui/monetary-display";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

import { useIsOff } from "@/features";
import { HrefLink } from "@/lib/router/HrefLink";
import { RecordFallback } from "@/pages/Patient/records/RecordPage";
import billsApi from "@/types/otp/billsApi";
import dayjs from "@/Utils/dayjs";
import query from "@/Utils/request/query";

import { MyInsurance } from "./MyInsurance";
import { usePatientAuth } from "./usePatientAuth";

export default function PatientBills() {
  const { t } = useTranslation();
  const { selectedPatient } = usePatientAuth();
  const isOff = useIsOff();
  return (
    <div className="container mx-auto max-w-5xl space-y-6 py-6 md:py-8">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight md:text-3xl">
          {t("my_bills")}
        </h1>
        {selectedPatient && (
          <p className="text-sm text-muted-foreground">
            {t("my_bills_description", { name: selectedPatient.name })}
          </p>
        )}
      </div>
      <Tabs defaultValue={isOff("books") ? "insurance" : "bills"}>
        <TabsList className="w-full sm:w-fit">
          {!isOff("books") && (
            <TabsTrigger value="bills">{t("my_bills")}</TabsTrigger>
          )}
          {!isOff("insurance") && (
            <TabsTrigger value="insurance">{t("my_insurance")}</TabsTrigger>
          )}
        </TabsList>
        <TabsContent value="bills" className="mt-4">
          <Bills />
        </TabsContent>
        <TabsContent value="insurance" className="mt-4">
          {selectedPatient && (
            <MyInsurance
              key={selectedPatient.id}
              patientId={selectedPatient.id}
            />
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}

function Bills() {
  const { t } = useTranslation();
  const { selectedPatient, phoneNumber, enabled, options } = usePatientAuth();
  const bills = useQuery({
    queryKey: ["patient_bills", phoneNumber, selectedPatient?.id],
    queryFn: query(billsApi.listBills, {
      queryParams: { patient: selectedPatient?.id },
      ...options,
    }),
    enabled: enabled && !!selectedPatient,
  });
  if (!bills.data)
    return (
      <RecordFallback
        isLoading={!bills.isError}
        error={bills.error}
        onRetry={() => bills.refetch()}
        errorTitle={t("could_not_load_bills")}
      />
    );
  if (!bills.data.bills.length)
    return (
      <EmptyState
        className="rounded-xl border border-dashed bg-card"
        icon={<ReceiptText className="size-6 text-muted-foreground" />}
        title={t("no_bills")}
        description={t("no_bills_description")}
      />
    );
  return (
    <ul className="grid grid-cols-1 gap-2.5">
      {bills.data.bills.map((bill) => (
        <li key={bill.id}>
          <HrefLink
            href={`/patient/bills/${bill.id}`}
            className="flex items-center gap-3 rounded-xl border bg-card p-4 hover:bg-muted/40"
          >
            <span className="min-w-0 flex-1">
              <span className="block truncate font-semibold">
                {bill.hospital}
              </span>
              <span className="block text-sm text-muted-foreground">
                {dayjs(bill.date).format("D MMM YYYY")} · {bill.number}
              </span>
              <span className="mt-1 inline-block">
                {bill.insurance === "claimed" ? (
                  <Badge variant="blue">{t("with_the_insurer")}</Badge>
                ) : bill.due > 0 ? (
                  <Badge variant="yellow">
                    {t("still_to_pay")}:{" "}
                    <MonetaryDisplay amount={bill.due} className="ml-1" />
                  </Badge>
                ) : (
                  <Badge variant="green">{t("nothing_to_pay")}</Badge>
                )}
              </span>
            </span>
            <MonetaryDisplay className="font-semibold" amount={bill.total} />
            <ChevronRight
              aria-hidden
              className="size-5 shrink-0 text-muted-foreground"
            />
          </HrefLink>
        </li>
      ))}
    </ul>
  );
}
