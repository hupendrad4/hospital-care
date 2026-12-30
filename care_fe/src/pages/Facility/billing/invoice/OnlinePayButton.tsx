import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, Smartphone } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { MonetaryDisplay } from "@/components/ui/monetary-display";
import { useIsOff } from "@/features";

import {
  type InvoiceRead,
  InvoiceStatus,
} from "@/types/billing/invoice/invoice";
import type { OnlinePayment } from "@/types/otp/billsApi";
import mutate from "@/Utils/request/mutate";
import query from "@/Utils/request/query";
import { HttpMethod, Type } from "@/Utils/request/types";

const list = {
  path: "/api/care_books/facility/{facilityId}/online/",
  method: HttpMethod.GET,
  TRes: Type<{ ready: boolean; is_test: boolean }>(),
} as const;
const start = {
  path: "/api/care_books/facility/{facilityId}/online/",
  method: HttpMethod.POST,
  TRes: Type<OnlinePayment>(),
  TBody: Type<{ invoice: string }>(),
} as const;
const check = {
  path: "/api/care_books/facility/{facilityId}/online/{id}/check/",
  method: HttpMethod.POST,
  TRes: Type<OnlinePayment>(),
} as const;

/** Pays through the payment company. Unlike the UPI code, it records itself. */
export function OnlinePayButton({
  facilityId,
  invoice,
}: {
  facilityId: string;
  invoice: InvoiceRead;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const isOff = useIsOff();
  const payable =
    !isOff("books") &&
    invoice.status === InvoiceStatus.issued &&
    !invoice.is_refund &&
    Number(invoice.total_gross) >
      Number(invoice.total_payments) + Number(invoice.total_credit_notes);
  const { data: setup } = useQuery({
    queryKey: ["online_payment", facilityId, invoice.id],
    queryFn: query(list, {
      pathParams: { facilityId },
      queryParams: { invoice: invoice.id },
      silent: true,
    }),
    enabled: payable,
    retry: false,
  });
  const begin = useMutation({
    mutationFn: mutate(start, { pathParams: { facilityId } }),
    onSuccess: () => setOpen(true),
  });
  const link = begin.data;
  const { data: checked } = useQuery<OnlinePayment>({
    queryKey: ["online_payment_check", link?.id],
    queryFn: query(check, {
      pathParams: { facilityId, id: link?.id ?? "" },
      body: {},
      silent: true,
    }),
    enabled: open && !!link,
    refetchInterval: ({ state }) =>
      ["paid", "expired", "cancelled"].includes(state.data?.status ?? "")
        ? false
        : 4000,
    retry: false,
  });
  const paid = checked?.status === "paid";
  useEffect(() => {
    if (paid)
      void client.invalidateQueries({ queryKey: ["invoice", invoice.id] });
  }, [paid, client, invoice.id]);

  if (!setup?.ready || (!payable && !open)) return null;
  return (
    <>
      <Button
        variant="outline_primary"
        disabled={begin.isPending}
        onClick={() => begin.mutate({ invoice: invoice.id })}
      >
        <Smartphone className="size-4" />
        {t("pay_online")}
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{t("pay_online")}</DialogTitle>
            <DialogDescription>{t("pay_online_staff_help")}</DialogDescription>
          </DialogHeader>
          {link && (
            <div className="flex flex-col items-center gap-3 text-center">
              <MonetaryDisplay
                className="text-3xl font-bold"
                amount={link.amount}
              />
              {paid ? (
                <p className="flex items-center gap-2 text-lg font-semibold text-green-800">
                  <CircleCheck aria-hidden />
                  {checked.is_extra
                    ? t("pay_online_extra")
                    : t("pay_online_paid")}
                </p>
              ) : (
                <>
                  <div className="rounded-lg border border-gray-300 bg-white p-4">
                    <QRCodeSVG
                      value={link.url}
                      size={240}
                      bgColor="#ffffff"
                      fgColor="#000000"
                      className="h-auto w-full max-w-60"
                    />
                  </div>
                  <p role="status">{t("pay_online_waiting")}</p>
                  <Button variant="outline" asChild>
                    <a href={link.url} target="_blank" rel="noreferrer">
                      {t("pay_online_open")}
                    </a>
                  </Button>
                </>
              )}
              {link.is_test && (
                <p className="rounded-md bg-yellow-50 p-3 text-left text-sm text-yellow-950">
                  {t("pay_online_test")}
                </p>
              )}
            </div>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
