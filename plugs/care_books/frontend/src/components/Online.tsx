import { ErrorState, Loading } from "@/components/Common";
import { Panel } from "@/components/Charts";
import { Table } from "@/components/Gst";
import { Empty, Notice } from "@/components/Parts";
import { Badge } from "@/components/ui/badge";
import { booksPath } from "@/lib/api";
import { useApi, useBooks, useT } from "@/lib/books";
import { formatDateTime } from "@/lib/format";
import { money } from "@/lib/money";
import type { OnlinePayments } from "@/types";

const label = (text: string) => text;
const STATUSES = {
  new: label("Being prepared"),
  open: label("Waiting for the patient"),
  paid: label("Paid"),
  expired: label("Too late, not paid"),
  cancelled: label("Stopped"),
  failed: label("Not made"),
};

export function Online() {
  const t = useT();
  const { facilityId } = useBooks();
  const list = useApi<OnlinePayments>(booksPath(facilityId, "online/"));
  if (list.error)
    return <ErrorState error={list.error} retry={() => void list.refetch()} />;
  if (!list.data) return <Loading />;
  const { ready, is_test, payments } = list.data;
  const extra = payments.filter((row) => row.is_extra);
  return (
    <>
      {!ready ? (
        <Notice>
          {t("Online payment is not set up. The person who looks after the server adds the keys of the payment company.")}
        </Notice>
      ) : (
        is_test && (
          <Notice>
            {t("Test mode: no real money moves. Do not use it for real patients.")}
          </Notice>
        )
      )}
      {extra.length > 0 && (
        <Notice>
          {t("Paid twice, give the money back: {{bills}}. It is kept as an advance of the patient.", {
            bills: extra.map((row) => `${row.bill} (${money(row.amount)})`).join(", "),
          })}
        </Notice>
      )}
      <Panel
        title={t("Online payments")}
        hint={t("A paid one is recorded on the bill by itself. The payment company sends the money to your bank some days later, less its charges.")}
      >
        {payments.length ? (
          <Table
            head={[t("Bill"), t("Amount"), t("Status"), t("Made by"), t("Date")]}
            rows={payments.map((row) => [
              row.bill || "–",
              money(row.amount),
              <span key="s" className="inline-flex flex-wrap justify-end gap-1">
                <Badge variant={row.status === "paid" ? "green" : "secondary"}>
                  {t(STATUSES[row.status])}
                </Badge>
                {row.is_test && <Badge variant="yellow">{t("Test")}</Badge>}
                {row.is_extra && <Badge variant="destructive">{t("Give back")}</Badge>}
              </span>,
              row.by || t("The patient"),
              formatDateTime(row.paid_at ?? row.made_at),
            ])}
          />
        ) : (
          <Empty>{t("No online payments yet.")}</Empty>
        )}
      </Panel>
    </>
  );
}
