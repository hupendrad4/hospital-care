import { useState } from "react";
import { toast } from "sonner";

import { Danger, FormDialog, Pick, TextField, Tick, Warnings } from "@/components/Form";
import { bloodbankPath } from "@/lib/api";
import { COMPONENTS, showGroup, tidyNumber } from "@/lib/blood";
import { useApi, useBloodbank, useT, useWrite } from "@/lib/bloodbank";
import type { Choice, People, RequestPage } from "@/types";

/** Hands one bag over. In an emergency a named doctor accepts what is missing. */
export function GiveDialog({
  request,
  choice,
  emergency,
  onClose,
}: {
  request: RequestPage;
  choice: Choice;
  emergency: boolean;
  onClose: () => void;
}) {
  const t = useT();
  const { facilityId } = useBloodbank();
  const [bag, setBag] = useState("");
  const [taker, setTaker] = useState("");
  const [normal, setNormal] = useState(false);
  const [redSeen, setRedSeen] = useState(false);
  const [reason, setReason] = useState("");
  const [doctor, setDoctor] = useState("");
  const [signed, setSigned] = useState(false);
  const [rhPositive, setRhPositive] = useState(false);
  const people = useApi<People>(bloodbankPath(facilityId, "people/"), {
    enabled: emergency,
  });
  const give = useWrite(
    (body: object) => ({ path: `requests/${request.id}/issue/`, body }),
    (result: { charge_problem: string }) => {
      toast.success(t("Bag given out"));
      if (result.charge_problem) toast.warning(result.charge_problem);
      onClose();
    },
  );
  const asksRh =
    emergency &&
    choice.group.endsWith("+") &&
    (choice.component === "platelets" ? redSeen : choice.component !== "plasma") &&
    choice.stops.some((stop) => ["rh", "group_unknown"].includes(stop.code));
  const same = tidyNumber(bag) === choice.bag_number;
  return (
    <FormDialog
      title={
        emergency
          ? t("EMERGENCY: give out bag {{bag}}", { bag: choice.bag_number })
          : t("Give out bag {{bag}}", { bag: choice.bag_number })
      }
      text={t("{{kind}}, group {{group}}, for {{name}}", {
        kind: t(COMPONENTS[choice.component]),
        group: showGroup(choice.group),
        name: request.patient.name,
      })}
      action={emergency ? t("Give out without these checks") : t("Give out")}
      destructive={emergency}
      ready={
        same &&
        Boolean(taker.trim()) &&
        normal &&
        (!emergency || (Boolean(reason.trim() && doctor) && signed && (!asksRh || rhPositive)))
      }
      pending={give.isPending}
      onClose={onClose}
      onSubmit={() =>
        give.mutate({
          unit: choice.id,
          bag_number: bag,
          taken_by: taker,
          looks_normal: normal,
          red_cells_seen: redSeen,
          emergency: emergency
            ? { reason, doctor, signed_request: signed, accept_rh_positive: rhPositive }
            : null,
        })
      }
    >
      {emergency && (
        <Danger
          title={t("Only to save a life. Missing now:")}
          items={choice.stops.map((stop) => stop.text)}
        />
      )}
      <Warnings items={choice.warnings} />
      <TextField
        text={t("Scan or type the number on the bag")}
        hint={bag && !same ? t("This is not the number of the chosen bag") : undefined}
        value={bag}
        onChange={setBag}
        most={40}
      />
      <TextField text={t("Who takes the bag")} value={taker} onChange={setTaker} />
      <Tick checked={normal} onChange={setNormal}>
        {t("I looked at the bag: no leak, no clots, normal colour, not cloudy")}
      </Tick>
      {choice.component === "platelets" && (
        <Tick checked={redSeen} onChange={setRedSeen}>
          {t("I can see red cells in this bag. It then needs a cross-match")}
        </Tick>
      )}
      {emergency && (
        <>
          <TextField text={t("Why there is no time")} long value={reason} onChange={setReason} most={1000} />
          <Pick
            text={t("Doctor who accepts this")}
            value={doctor}
            onChange={setDoctor}
            options={Object.fromEntries((people.data?.doctors ?? []).map((p) => [p.id, p.name]))}
          />
          <Tick checked={signed} onChange={setSigned}>
            {t("I have this doctor's signed paper request")}
          </Tick>
          {asksRh && (
            <Tick checked={rhPositive} onChange={setRhPositive}>
              {t("There is no Rh negative blood. The doctor accepts Rh positive, and the patient has no known Rh antibodies")}
            </Tick>
          )}
          <p className="text-sm text-muted-foreground">
            {t("Take a sample and do the cross-match straight after this. The doctor's name and the reason stay on the record.")}
          </p>
        </>
      )}
    </FormDialog>
  );
}
