import { Ban, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ErrorState, Loading, Section } from "@/components/Common";
import {
  ExtraDialog,
  HoldDialog,
  OrderDialog,
  useLateWarning,
} from "@/components/DietDialogs";
import { ReasonDialog } from "@/components/ReasonDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { kitchenPath } from "@/lib/api";
import { formatDateTime, formatDay } from "@/lib/format";
import { useApi, useKitchen, useT, useWrite } from "@/lib/kitchen";
import { CHOICES, EXTRA_STATUSES, rupees, STATUSES } from "@/lib/meals";
import type { Hold, Order, Visit } from "@/types";

type Open = "order" | "extra" | "hold" | { change: Hold } | { stop: Hold } | null;

/** The Diet tab of a patient's visit, for doctors and nurses. */
export function EncounterDiet({ encounterId }: { encounterId: string }) {
  const t = useT();
  const { facilityId, config } = useKitchen();
  const [open, setOpen] = useState<Open>(null);
  const close = () => setOpen(null);
  const visit = useApi<Visit>(kitchenPath(facilityId, `visits/${encounterId}/`));
  if (visit.error)
    return <ErrorState error={visit.error} retry={() => void visit.refetch()} />;
  if (!visit.data) return <Loading />;
  const data = visit.data;
  const can = config.permissions.order && data.admitted;
  const dialog = { encounterId, visit: data, onClose: close };
  return (
    <div className="@container flex flex-col gap-6 py-4">
      {!data.admitted && (
        <p className="rounded-lg border p-3 text-sm">
          {t("This patient is not admitted now, so the kitchen sends no meals.")}
        </p>
      )}
      {data.holds.map((hold) => (
        <HoldAlert
          key={hold.id}
          hold={hold}
          now={data.now}
          onChange={can ? () => setOpen({ change: hold }) : undefined}
          onStop={can ? () => setOpen({ stop: hold }) : undefined}
        />
      ))}
      <Section
        title={t("Diet")}
        actions={
          can && (
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" onClick={() => setOpen("hold")}>
                {t("Nothing by mouth")}
              </Button>
              <Button onClick={() => setOpen("order")}>
                {data.current ? t("Change diet") : t("Set diet")}
              </Button>
            </div>
          )
        }
      >
        <div className="flex flex-col gap-3 rounded-lg border bg-card p-4 text-sm">
          {data.allergies === null ? (
            <p>{t("You do not have access to this patient's allergies.")}</p>
          ) : data.allergies.length ? (
            <p className="flex items-start gap-1 font-semibold text-red-800">
              <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
              {t("Food allergy: {{list}}", {
                list: data.allergies
                  .map((a) => (a.criticality === "high" ? `${a.name} (${t("high risk")})` : a.name))
                  .join(", "),
              })}
            </p>
          ) : (
            <p>{t("No food allergies are recorded in CARE.")}</p>
          )}
          {data.current ? (
            <OrderText order={data.current} />
          ) : (
            <p className="font-medium">
              {data.admitted
                ? t("No diet set. The kitchen cannot prepare meals until you set one.")
                : t("No diet set.")}
            </p>
          )}
          {data.planned.map((order) => (
            <div key={order.id} className="border-t pt-3">
              <p className="mb-1 font-medium">
                {t("Planned from {{time}}", { time: formatDateTime(order.start) })}
              </p>
              <OrderText order={order} />
            </div>
          ))}
        </div>
      </Section>
      <Section
        title={t("Meals for visitors")}
        actions={
          can &&
          data.meals.length > 0 && (
            <Button variant="outline" onClick={() => setOpen("extra")}>
              {t("Order a visitor meal")}
            </Button>
          )
        }
      >
        <Extras visit={data} mayCancel={config.permissions.order} />
      </Section>
      <Section title={t("Last meals")}>
        {data.trays.length ? (
          <ul className="divide-y rounded-lg border bg-card text-sm">
            {data.trays.map((tray) => (
              <li
                key={`${tray.day} ${tray.meal}`}
                className="flex flex-wrap items-center gap-x-4 gap-y-1 p-3"
              >
                <span className="min-w-48 flex-1">
                  <b>
                    {tray.meal}, {formatDay(tray.day)}
                  </b>
                  <br />
                  {tray.diet}
                  {tray.reason && `. ${tray.reason}`}
                </span>
                <Badge variant={tray.status === "not_eaten" ? "orange" : "secondary"}>
                  {t(STATUSES[tray.status])}
                </Badge>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">
            {t("The kitchen has not marked any meals yet.")}
          </p>
        )}
      </Section>
      <History visit={data} />
      {open === "order" && <OrderDialog {...dialog} />}
      {open === "extra" && <ExtraDialog {...dialog} />}
      {open === "hold" && <HoldDialog {...dialog} />}
      {typeof open === "object" && open && "change" in open && (
        <HoldDialog {...dialog} hold={open.change} />
      )}
      {typeof open === "object" && open && "stop" in open && (
        <StopDialog encounterId={encounterId} hold={open.stop} onClose={close} />
      )}
    </div>
  );
}

function OrderText({ order }: { order: Order }) {
  const t = useT();
  return (
    <div className="flex flex-col gap-1 [overflow-wrap:anywhere]">
      <p className="text-base">
        <b>{order.diet}</b> · {t(CHOICES[order.choice])}
      </p>
      {order.avoid && (
        <p className="font-semibold text-red-800">
          {t("Do not give: {{list}}", { list: order.avoid })}
        </p>
      )}
      {order.instructions && <p>{order.instructions}</p>}
      <p className="text-xs text-muted-foreground">
        {t("Set by {{name}}, {{time}}", {
          name: order.by ?? t("Unknown"),
          time: formatDateTime(order.at),
        })}
      </p>
    </div>
  );
}

function HoldAlert({
  hold,
  now,
  onChange,
  onStop,
}: {
  hold: Hold;
  now: string;
  onChange?: () => void;
  onStop?: () => void;
}) {
  const t = useT();
  const begun = new Date(hold.start) <= new Date(now);
  return (
    <div
      role="alert"
      className="flex flex-wrap items-start justify-between gap-3 rounded-lg border-2 border-red-600 bg-red-50 p-4 text-sm text-red-950"
    >
      <div className="min-w-0 [overflow-wrap:anywhere]">
        <h2 className="flex items-center gap-2 text-base leading-6 font-semibold">
          <Ban className="size-5" aria-hidden />
          {begun ? t("Nothing by mouth now") : t("Nothing by mouth is planned")}
        </h2>
        <p>
          {hold.end
            ? t("From {{start}} until {{end}}", {
                start: formatDateTime(hold.start),
                end: formatDateTime(hold.end),
              })
            : t("From {{start}} until you end it", { start: formatDateTime(hold.start) })}
        </p>
        {hold.reason && <p>{hold.reason}</p>}
        <p className="text-xs">
          {t("Set by {{name}}, {{time}}", {
            name: hold.by ?? t("Unknown"),
            time: formatDateTime(hold.at),
          })}
        </p>
      </div>
      {onChange && onStop && (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={onChange}>
            {t("Change times")}
          </Button>
          <Button size="sm" onClick={onStop}>
            {begun ? t("End now") : t("Cancel it")}
          </Button>
        </div>
      )}
    </div>
  );
}

function StopDialog({
  encounterId,
  hold,
  onClose,
}: {
  encounterId: string;
  hold: Hold;
  onClose: () => void;
}) {
  const t = useT();
  const warn = useLateWarning();
  const stop = useWrite(
    () => ({ path: `visits/${encounterId}/hold/${hold.id}/stop/` }),
    (result: { past_cutoff: string[] }) => {
      warn(result);
      onClose();
    },
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("End nothing by mouth?")}</DialogTitle>
          <DialogDescription>
            {t("The kitchen will send food again from the next meal. Only do this if the patient may eat.")}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button disabled={stop.isPending} onClick={() => stop.mutate(undefined)}>
            {t("The patient may eat")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Extras({ visit, mayCancel }: { visit: Visit; mayCancel: boolean }) {
  const t = useT();
  const cancel = useWrite(
    ({ id, reason }: { id: string; reason: string }) => ({
      path: `extras/${id}/cancel/`,
      body: { reason },
    }),
    () => toast.success(t("Visitor meal cancelled")),
  );
  if (!visit.extras.length)
    return <p className="text-sm text-muted-foreground">{t("None ordered.")}</p>;
  return (
    <ul className="divide-y rounded-lg border bg-card text-sm">
      {visit.extras.map((extra) => (
        <li key={extra.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 p-3">
          <span className="min-w-48 flex-1 [overflow-wrap:anywhere]">
            <b>
              {extra.meal}, {formatDay(extra.day)}
            </b>
            <br />
            {extra.quantity} × {t(CHOICES[extra.choice])}
            {extra.note && `. ${extra.note}`}
            {extra.cancel_reason && `. ${extra.cancel_reason}`}
          </span>
          {extra.amount && extra.status === "delivered" && (
            <span>{t("Charged {{price}}", { price: rupees(extra.amount) })}</span>
          )}
          <Badge variant={extra.status === "delivered" ? "green" : "secondary"}>
            {t(EXTRA_STATUSES[extra.status])}
          </Badge>
          {mayCancel && extra.status !== "cancelled" && (
            <ReasonDialog
              size="sm"
              destructive
              action={t("Cancel this meal")}
              description={
                extra.status === "delivered"
                  ? t("If it was charged, the charge is taken off the bill.")
                  : undefined
              }
              pending={cancel.isPending}
              onConfirm={(reason) => cancel.mutate({ id: extra.id, reason })}
            />
          )}
        </li>
      ))}
    </ul>
  );
}

function History({ visit }: { visit: Visit }) {
  const t = useT();
  if (!visit.past_orders.length && !visit.past_holds.length) return null;
  return (
    <Section title={t("Earlier orders")}>
      <ul className="divide-y rounded-lg border bg-card text-sm">
        {visit.past_holds.map((hold) => (
          <li key={hold.id} className="p-3">
            <b>{t("Nothing by mouth")}</b>
            <p>
              {hold.withdrawn
                ? t("Planned from {{time}}, but cancelled", { time: formatDateTime(hold.start) })
                : t("From {{start}} until {{end}}", {
                    start: formatDateTime(hold.start),
                    end: hold.end ? formatDateTime(hold.end) : "",
                  })}
            </p>
            {hold.reason && <p>{hold.reason}</p>}
          </li>
        ))}
        {visit.past_orders.map((order) => (
          <li key={order.id} className="p-3">
            <p>{t("From {{time}}", { time: formatDateTime(order.start) })}</p>
            <OrderText order={order} />
          </li>
        ))}
      </ul>
    </Section>
  );
}
