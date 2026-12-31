import { useQuery } from "@tanstack/react-query";
import {
  Banknote,
  CircleCheck,
  MessageCircle,
  QrCode,
  Smartphone,
} from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { useEffect, useEffectEvent, useState } from "react";

import { ErrorState, Labelled, linkButton, Loading } from "@/components/Common";
import { Button } from "@/components/ui/button";
import {
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { opdPath, request } from "@/lib/api";
import { rupees, upiLink } from "@/lib/money";
import { useOpd, useT, useWrite } from "@/lib/opd";
import { whatsAppLink } from "@/lib/whatsapp";
import type { Link, Paid } from "@/types";

export interface Bill {
  booking: string;
  amount: string | number;
  name: string;
  phone: string | null;
  doctor: string;
  /** Already in the queue: then only the money is missing. */
  inQueue?: boolean;
}
type Way = "cash" | "qr";
type Take = { method: "cash" | "upi"; reference?: string };

/** Fee first, then the queue. Nothing is recorded until the money is in hand. */
export function PayFee({
  bill,
  onDone,
}: {
  bill: Bill;
  /** `paid` is false when the patient will pay later. */
  onDone: (label: string | null, paid: boolean) => void;
}) {
  const t = useT();
  const { config } = useOpd();
  const [way, setWay] = useState<Way | null>(null);
  const [paid, setPaid] = useState<Paid | null>(null);
  const take = useWrite<Take, Paid>((body) => ({
    path: `bookings/${bill.booking}/pay/`,
    body: { ...body, amount: bill.amount },
  }));
  const later = useWrite<void, { label: string }>(() => ({
    path: `bookings/${bill.booking}/arrive/`,
  }));
  const finish = useEffectEvent(() => paid && onDone(paid.label, true));
  useEffect(() => {
    if (!paid) return;
    // Long enough to see the green button.
    const timer = window.setTimeout(() => finish(), 1200);
    return () => window.clearTimeout(timer);
  }, [paid]);
  const amount = rupees(bill.amount);
  const received = (
    method: Take["method"],
    text: string,
    reference?: string,
  ) => (
    <Received
      text={text}
      amount={amount}
      paid={Boolean(paid)}
      busy={take.isPending}
      onClick={() => take.mutate({ method, reference }, { onSuccess: setPaid })}
    />
  );
  const choice = (id: Way, icon: React.ReactNode, text: string) => (
    <Button
      size="xl"
      variant={way === id ? "default" : "outline"}
      className="h-14 text-lg"
      aria-pressed={way === id}
      disabled={take.isPending || Boolean(paid)}
      onClick={() => setWay(id)}
    >
      {icon}
      {text}
    </Button>
  );
  return (
    <>
      <DialogHeader>
        <DialogTitle className="text-xl">{t("Doctor's fee")}</DialogTitle>
        <DialogDescription className="text-base">
          {bill.name} · {bill.doctor}
        </DialogDescription>
      </DialogHeader>
      <p className="text-center text-5xl font-bold tabular-nums">{amount}</p>
      <div className="grid grid-cols-2 gap-2">
        {choice("qr", <QrCode />, t("Pay by QR"))}
        {choice("cash", <Banknote />, t("Cash"))}
      </div>
      {way === "cash" && received("cash", t("Cash received"))}
      {way === "qr" &&
        (config.online ? (
          <CompanyCode bill={bill} paid={paid} onPaid={setPaid} />
        ) : config.upi ? (
          <OwnCode
            bill={bill}
            upi={config.upi}
            paid={Boolean(paid)}
            received={received}
          />
        ) : (
          <p className="rounded-md border-2 border-amber-300 bg-amber-50 p-3 text-base text-amber-950 dark:bg-amber-950 dark:text-amber-50">
            {t(
              "No QR code yet. The administrator adds the hospital's UPI ID in Accounts settings.",
            )}
          </p>
        ))}
      {!paid && !bill.inQueue && (
        <Button
          size="lg"
          variant="ghost"
          className="h-auto min-h-11 py-2 whitespace-normal"
          disabled={later.isPending || take.isPending}
          onClick={() =>
            later.mutate(undefined, {
              onSuccess: ({ label }) => onDone(label, false),
            })
          }
        >
          {t("Will pay later. Add to the queue")}
        </Button>
      )}
    </>
  );
}

/** Turns green when the money is recorded. */
function Received({
  text,
  amount,
  paid,
  busy,
  onClick,
}: {
  text: string;
  amount: string;
  paid: boolean;
  busy: boolean;
  onClick: () => void;
}) {
  if (paid) return <Green amount={amount} />;
  return (
    <Button
      size="xl"
      className="h-auto min-h-16 w-full text-lg whitespace-normal"
      disabled={busy}
      onClick={onClick}
    >
      {text} · {amount}
    </Button>
  );
}

function Green({ amount }: { amount: string }) {
  const t = useT();
  return (
    <p
      role="status"
      className="flex h-16 w-full items-center justify-center gap-2 rounded-md bg-green-700 text-lg font-bold text-white"
    >
      <CircleCheck aria-hidden />
      {t("{{amount}} paid", { amount })}
    </p>
  );
}

function Code({ value }: { value: string }) {
  return (
    // Always dark on white, or phones cannot read it.
    <div className="mx-auto rounded-lg border border-gray-300 bg-white p-3">
      <QRCodeSVG
        value={value}
        size={176}
        bgColor="#ffffff"
        fgColor="#000000"
        className="h-auto w-full max-w-44"
      />
    </div>
  );
}

/** The hospital's own UPI ID. Nobody tells us when it is paid, so a person looks. */
function OwnCode({
  bill,
  upi,
  paid,
  received,
}: {
  bill: Bill;
  upi: { id: string; name: string };
  paid: boolean;
  received: (
    method: "upi",
    text: string,
    reference?: string,
  ) => React.ReactNode;
}) {
  const t = useT();
  const [reference, setReference] = useState("");
  const link = upiLink(upi, bill.amount, `OPD ${bill.booking.slice(0, 8)}`);
  return (
    <>
      <div className="grid items-center gap-3 sm:grid-cols-[auto_1fr]">
        <Code value={link} />
        <p className="text-center text-base sm:text-left">
          {t("Scan with PhonePe, Google Pay, Paytm or any UPI app.")}
          <b className="block">{upi.name}</b>
          <span className="text-sm wrap-anywhere">{upi.id}</span>
        </p>
      </div>
      {/* Only on a phone: a computer has no payment app to open. */}
      <div className="pointer-fine:hidden">
        <a
          className={linkButton({
            size: "lg",
            variant: "outline",
            className: "h-auto min-h-11 w-full py-2 whitespace-normal",
          })}
          href={link}
        >
          <Smartphone />
          {t("Open a payment app on this phone")}
        </a>
      </div>
      {!paid && (
        <Labelled
          text={t("UPI reference number (optional)")}
          hint={t("Look on the hospital's phone first: has the money come?")}
        >
          {(id) => (
            <Input
              id={id}
              inputMode="numeric"
              autoComplete="off"
              maxLength={60}
              value={reference}
              onChange={(event) => setReference(event.target.value)}
            />
          )}
        </Labelled>
      )}
      {/* Always in sight, also on a small phone. */}
      <div className="sticky bottom-0 bg-inherit py-1">
        {received("upi", t("Money received"), reference.trim() || undefined)}
      </div>
    </>
  );
}

/** The payment company's page. It says itself when the money has arrived. */
function CompanyCode({
  bill,
  paid,
  onPaid,
}: {
  bill: Bill;
  paid: Paid | null;
  onPaid: (paid: Paid) => void;
}) {
  const t = useT();
  const { facilityId, key, config } = useOpd();
  const post = <T,>(step: string, signal: AbortSignal) =>
    request<T>(opdPath(facilityId, `online_fees/${bill.booking}/${step}/`), {
      method: "POST",
      body: {},
      signal,
    });
  const link = useQuery({
    queryKey: [...key, "fee-link", bill.booking],
    queryFn: ({ signal }) => post<Link>("start", signal),
    meta: { persist: false },
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
  });
  const check = useQuery({
    queryKey: [...key, "fee-check", bill.booking],
    queryFn: ({ signal }) => post<Paid>("check", signal),
    enabled: Boolean(link.data) && !paid,
    refetchInterval: 4000,
    meta: { persist: false },
    gcTime: 0,
    retry: false,
  });
  const done = check.data?.paid ? check.data : null;
  const tell = useEffectEvent(onPaid);
  useEffect(() => {
    if (done) tell(done);
  }, [done]);
  if (link.error)
    return <ErrorState error={link.error} retry={() => void link.refetch()} />;
  if (!link.data) return <Loading />;
  if (paid) return <Green amount={rupees(link.data.amount)} />;
  const chat = whatsAppLink(
    bill.phone,
    t("Pay {{amount}} to {{hospital}}: {{link}}", {
      amount: rupees(link.data.amount),
      hospital: config.hospital,
      link: link.data.url,
      interpolation: { escapeValue: false },
    }),
  );
  return (
    <>
      <Code value={link.data.url} />
      <p role="status" className="text-center text-base">
        {t("Scan with the phone's camera and pay. This turns green by itself.")}
      </p>
      {link.data.is_test && (
        <p className="text-center text-sm">
          {t("Test only. No real money moves.")}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <a
          className={linkButton({
            size: "lg",
            variant: "outline",
            className: "h-auto min-h-11 grow py-2 whitespace-normal",
          })}
          href={link.data.url}
          target="_blank"
          rel="noreferrer"
        >
          <Smartphone />
          {t("Open the payment page")}
        </a>
        {chat && (
          <a
            className={linkButton({
              size: "lg",
              variant: "outline",
              className: "h-auto min-h-11 grow py-2 whitespace-normal",
            })}
            href={chat}
            target="_blank"
            rel="noreferrer"
          >
            <MessageCircle />
            {t("Send by WhatsApp")}
          </a>
        )}
      </div>
    </>
  );
}
