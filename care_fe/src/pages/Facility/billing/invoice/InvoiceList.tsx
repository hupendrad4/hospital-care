import { QrCode } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";

import Page from "@/components/Common/Page";
import GenericQRScanDialog from "@/components/Scan/GenericQRScanDialog";
import { Button } from "@/components/ui/button";

import { useBarcodeScanner } from "@/hooks/useBarcodeScanner";
import { navigate } from "@/lib/router/navigate";
import InvoicesData from "./InvoicesData";

function InvoiceList({
  facilityId,
  accountId,
}: {
  facilityId: string;
  accountId?: string;
}) {
  const { t } = useTranslation();
  const [scanDialogOpen, setScanDialogOpen] = useState(false);

  const handleScanSuccess = (scannedData: string) => {
    try {
      const parsed = JSON.parse(scannedData);
      if (parsed.inv) {
        setScanDialogOpen(false);
        navigate({
          to: "/facility/$facilityId/billing/invoices/$invoiceId",
          params: { facilityId, invoiceId: parsed.inv },
        });
        return;
      } else {
        toast.error(t("invalid_qr_code"));
      }
    } catch {
      return;
    }
  };

  useBarcodeScanner({
    onScan: handleScanSuccess,
    enabled: !scanDialogOpen,
  });

  return (
    <Page title={t("invoices")} hideTitleOnPage>
      <div className="container mx-auto space-y-4">
        <div>
          <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h1 className="text-2xl font-semibold tracking-tight text-gray-950">
                {t("invoice_management")}
              </h1>
              <p className="text-sm text-gray-600">
                {accountId
                  ? t("view_and_manage_account_invoices")
                  : t("view_and_manage_invoices")}
              </p>
            </div>
            <Button
              variant="outline"
              aria-label={t("scan_invoice_qr")}
              onClick={() => setScanDialogOpen(true)}
              className="hidden shrink-0 sm:flex"
            >
              <QrCode className="size-4" />
              <span> {t("scan_invoice_qr")}</span>
            </Button>
          </div>
          <InvoicesData
            facilityId={facilityId}
            accountId={accountId}
            showIdentifierFilter
          />
        </div>
      </div>

      <GenericQRScanDialog
        open={scanDialogOpen}
        onOpenChange={setScanDialogOpen}
        onScanSuccess={handleScanSuccess}
        title={t("scan_qr")}
      />
    </Page>
  );
}

export default InvoiceList;
