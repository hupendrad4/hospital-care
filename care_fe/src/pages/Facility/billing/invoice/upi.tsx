import { useQuery } from "@tanstack/react-query";
import { QrCode } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { MonetaryDisplay } from "@/components/ui/monetary-display";

import {
  type InvoiceRead,
  InvoiceStatus,
} from "@/types/billing/invoice/invoice";
import { isPositive, round, subtract } from "@/Utils/decimal";
import query from "@/Utils/request/query";
import { HttpMethod, Type } from "@/Utils/request/types";

interface PaidTo {
  id: string;
  name: string;
  gstin?: string;
}

/** From the accounts add-on. Without it, or without a UPI ID, bills show no QR code. */
const upiRoute = {
  path: "/api/care_books/facility/{facilityId}/upi/",
  method: HttpMethod.GET,
  TRes: Type<PaidTo>(),
} as const;

export interface UpiPayment {
  uri: string;
  id: string;
  name: string;
  amount: string;
}

/** What is still to be paid on this bill, as a UPI link that fills in the amount. */
export function useUpiPayment(facilityId: string, invoice?: InvoiceRead) {
  const payable =
    !!invoice && invoice.status === InvoiceStatus.issued && !invoice.is_refund;
  const { data, isLoading } = useQuery({
    queryKey: ["upi", facilityId],
    queryFn: query(upiRoute, { pathParams: { facilityId }, silent: true }),
    enabled: !!invoice,
    retry: false,
  });
  if (!payable || !data?.id) {
    return { payment: undefined, gstin: data?.gstin, isLoading };
  }
  const amount = round(
    subtract(
      subtract(invoice.total_gross, invoice.total_payments),
      invoice.total_credit_notes,
    ),
  );
  const fields = {
    pn: data.name,
    am: amount,
    cu: "INR",
    tn: `Bill ${invoice.number}`,
  };
  const uri = `upi://pay?pa=${data.id}&${Object.entries(fields)
    .map(([key, value]) => `${key}=${encodeURIComponent(value)}`)
    .join("&")}`;
  return {
    payment: isPositive(amount) ? { ...data, amount, uri } : undefined,
    gstin: data.gstin,
    isLoading: false,
  };
}

/** The hospital is not told when a UPI payment arrives, so staff check and record it. */
export function UpiButton({ payment }: { payment: UpiPayment }) {
  const { t } = useTranslation();
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="outline_primary">
          <QrCode className="size-4" />
          {t("upi_qr")}
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t("upi_scan_to_pay")}</DialogTitle>
          <DialogDescription>{t("upi_scan_help")}</DialogDescription>
        </DialogHeader>
        <div className="flex flex-col items-center gap-3 text-center">
          <MonetaryDisplay
            className="text-3xl font-bold"
            amount={payment.amount}
          />
          {/* Always dark on white, or phones cannot read it. */}
          <div className="rounded-lg border border-gray-300 bg-white p-4">
            <QRCodeSVG
              value={payment.uri}
              size={240}
              bgColor="#ffffff"
              fgColor="#000000"
              className="h-auto w-full max-w-60"
            />
          </div>
          <div>
            <p className="text-lg font-semibold">{payment.name}</p>
            <p className="wrap-anywhere">{payment.id}</p>
          </div>
          <p className="rounded-md bg-yellow-50 p-3 text-left text-sm text-yellow-950">
            {t("upi_record_after")}
          </p>
        </div>
      </DialogContent>
    </Dialog>
  );
}
