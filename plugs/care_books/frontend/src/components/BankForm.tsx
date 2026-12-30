import { useState } from "react";

import { Choice, Labelled } from "@/components/Common";
import { RupeeInput, useSaved } from "@/components/Parts";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useBooks, useT, useWrite } from "@/lib/books";

export function BankForm({ onClose }: { onClose: () => void }) {
  const t = useT();
  const { today } = useBooks().config;
  const saved = useSaved();
  const [draft, setDraft] = useState({
    kind: "to_bank",
    amount: "",
    date: today,
    reference: "",
  });
  const set = (change: Partial<typeof draft>) => setDraft({ ...draft, ...change });
  const save = useWrite(
    () => ({ path: "bank/", body: draft }),
    (result) => {
      saved(result);
      onClose();
    },
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("Cash to or from the bank")}</DialogTitle>
          <DialogDescription>
            {t("This only records it. No money is moved by this page.")}
          </DialogDescription>
        </DialogHeader>
        <Labelled text={t("What happened")}>
          {(id) => (
            <Choice
              id={id}
              value={draft.kind}
              onChange={(kind) => kind && set({ kind })}
              options={{
                to_bank: t("Cash was taken to the bank"),
                from_bank: t("Cash was brought from the bank"),
              }}
            />
          )}
        </Labelled>
        <Labelled text={t("Amount")}>
          {(id) => (
            <RupeeInput
              id={id}
              value={draft.amount}
              onChange={(e) => set({ amount: e.target.value })}
            />
          )}
        </Labelled>
        <Labelled text={t("Date")}>
          {(id) => (
            <Input
              id={id}
              type="date"
              max={today}
              value={draft.date}
              onChange={(e) => set({ date: e.target.value })}
            />
          )}
        </Labelled>
        <Labelled text={t("Slip number, if any")}>
          {(id) => (
            <Input
              id={id}
              maxLength={100}
              value={draft.reference}
              onChange={(e) => set({ reference: e.target.value })}
            />
          )}
        </Labelled>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            {t("Go back")}
          </Button>
          <Button
            disabled={!(Number(draft.amount) > 0) || !draft.date || save.isPending}
            onClick={() => save.mutate(undefined)}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
