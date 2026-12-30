import { useState } from "react";
import { toast } from "sonner";

import { Labelled, Section } from "@/components/Common";
import { Empty } from "@/components/Parts";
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
import type { Item, Supplier } from "@/types";

export function Suppliers() {
  const t = useT();
  const { suppliers, permissions } = useBooks().config;
  const [editing, setEditing] = useState<Supplier | "new" | null>(null);
  return (
    <Section
      title={t("Suppliers")}
      actions={
        permissions.enter && (
          <Button size="sm" onClick={() => setEditing("new")}>
            {t("Add a supplier")}
          </Button>
        )
      }
    >
      {!suppliers.length && <Empty>{t("No suppliers yet")}</Empty>}
      <ul className="grid grid-cols-[repeat(auto-fill,minmax(16rem,1fr))] gap-3">
        {suppliers.map((supplier) => (
          <li
            key={supplier.id}
            className="flex items-start justify-between gap-2 rounded-lg border bg-card p-3 text-sm"
          >
            <span className="min-w-0 [overflow-wrap:anywhere]">
              <b className="block">{supplier.name}</b>
              {supplier.phone && <span className="block">{supplier.phone}</span>}
              {supplier.gstin && (
                <span className="block text-muted-foreground">
                  {t("GSTIN")} {supplier.gstin}
                </span>
              )}
            </span>
            {permissions.enter && (
              <Button size="sm" variant="outline" onClick={() => setEditing(supplier)}>
                {t("Change")}
              </Button>
            )}
          </li>
        ))}
      </ul>
      {editing && (
        <SupplierForm
          supplier={editing === "new" ? undefined : editing}
          onClose={() => setEditing(null)}
        />
      )}
    </Section>
  );
}

export function SupplierForm({
  supplier,
  onClose,
  onSaved,
}: {
  supplier?: Supplier;
  onClose: () => void;
  onSaved?: (id: string) => void;
}) {
  const t = useT();
  const [draft, setDraft] = useState({
    name: supplier?.name ?? "",
    phone: supplier?.phone ?? "",
    gstin: supplier?.gstin ?? "",
  });
  const save = useWrite(
    () => ({
      path: supplier ? `suppliers/${supplier.id}/` : "suppliers/",
      method: supplier ? "PUT" : "POST",
      body: draft,
    }),
    (result: Item) => {
      toast.success(t("Saved"));
      onSaved?.(result.id);
      onClose();
    },
  );
  const stop = useWrite(
    () => ({ path: `suppliers/${supplier?.id}/`, method: "DELETE" }),
    () => {
      toast.success(t("Saved"));
      onClose();
    },
  );
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {supplier ? t("Change supplier") : t("Add a supplier")}
          </DialogTitle>
          <DialogDescription>
            {t("Expenses already entered keep their supplier.")}
          </DialogDescription>
        </DialogHeader>
        <Labelled text={t("Name")}>
          {(id) => (
            <Input
              id={id}
              maxLength={120}
              value={draft.name}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            />
          )}
        </Labelled>
        <Labelled text={t("Phone")}>
          {(id) => (
            <Input
              id={id}
              type="tel"
              maxLength={20}
              value={draft.phone}
              onChange={(e) => setDraft({ ...draft, phone: e.target.value })}
            />
          )}
        </Labelled>
        <Labelled
          text={t("GSTIN, if they have one")}
          hint={t("Only its length and form are checked, not whether it is real.")}
        >
          {(id) => (
            <Input
              id={id}
              maxLength={20}
              value={draft.gstin}
              onChange={(e) => setDraft({ ...draft, gstin: e.target.value })}
            />
          )}
        </Labelled>
        <DialogFooter>
          {supplier && (
            <Button
              variant="destructive"
              disabled={stop.isPending}
              onClick={() => stop.mutate(undefined)}
            >
              {t("Stop using this supplier")}
            </Button>
          )}
          <Button
            disabled={!draft.name.trim() || save.isPending}
            onClick={() => save.mutate(undefined)}
          >
            {t("Save")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
