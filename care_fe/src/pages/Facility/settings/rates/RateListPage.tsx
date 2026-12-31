import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Plus, Settings2, Upload } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";

import { cn } from "@/lib/utils";

import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  MonetaryAmountInput,
  MonetaryDisplay,
} from "@/components/ui/monetary-display";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import PageHeadTitle from "@/components/Common/PageHeadTitle";
import { TableSkeleton } from "@/components/Common/SkeletonLoading";
import ErrorPage from "@/components/ErrorPages/DefaultErrorPage";

import { usePermissions } from "@/context/PermissionContext";
import useCurrentFacility from "@/pages/Facility/utils/useCurrentFacility";
import {
  ResourceCategoryRead,
  ResourceCategoryResourceType,
} from "@/types/base/resourceCategory/resourceCategory";
import resourceCategoryApi from "@/types/base/resourceCategory/resourceCategoryApi";
import { ChargeItemDefinitionStatus } from "@/types/billing/chargeItemDefinition/chargeItemDefinition";
import chargeItemDefinitionApi from "@/types/billing/chargeItemDefinition/chargeItemDefinitionApi";
import query from "@/Utils/request/query";
import { Link } from "@tanstack/react-router";

import {
  fromCsv,
  isPrice,
  listedPrice,
  planImport,
  samePrice,
  taxInside,
  taxOnTop,
  toCsv,
  type Known,
  type Plan,
} from "./rates";
import { addRate, changeJob, saveAll } from "./saveRates";

interface Rate extends Known {
  slug: string;
  group: string;
  inside: string;
  onTop: string;
}

const PAGE = 50;
const ALL = "all";
const NONE = "none";

/** Every price of the hospital on one page. Bills, beds and the add-ons read these. */
export function RateListPage({ facilityId }: { facilityId: string }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const { facility } = useCurrentFacility();
  const { hasPermission } = usePermissions();
  const mayChange = hasPermission(
    "can_write_charge_item_definition",
    facility?.root_org_permissions ?? [],
  );

  const [search, setSearch] = useState("");
  const [group, setGroup] = useState(ALL);
  const [page, setPage] = useState(0);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [adding, setAdding] = useState(false);
  const [plan, setPlan] = useState<Plan<Rate> | null>(null);
  const [saving, setSaving] = useState<{ done: number; of: number } | null>(
    null,
  );
  const file = useRef<HTMLInputElement>(null);

  const list = useQuery({
    queryKey: ["chargeItemDefinitions", facilityId, "rate-list"],
    queryFn: query.paginated(chargeItemDefinitionApi.listChargeItemDefinition, {
      pathParams: { facilityId },
      queryParams: { status: ChargeItemDefinitionStatus.active },
    }),
  });
  const groups = useQuery({
    queryKey: ["resourceCategories", facilityId, "rate-list"],
    queryFn: query.paginated(resourceCategoryApi.list, {
      pathParams: { facilityId },
      queryParams: {
        resource_type: ResourceCategoryResourceType.charge_item_definition,
      },
    }),
  });
  const groupList = (groups.data?.results ?? []) as ResourceCategoryRead[];

  const rates = useMemo<Rate[]>(
    () =>
      (list.data?.results ?? [])
        .map((item) => ({
          slug: item.slug,
          code: item.slug_config.slug_value,
          name: item.title,
          group: item.category?.title ?? "",
          price: listedPrice(item.price_components),
          inside: taxInside(item.price_components).toString(),
          onTop: taxOnTop(item.price_components).toString(),
        }))
        .sort(
          (a, b) =>
            a.group.localeCompare(b.group) || a.name.localeCompare(b.name),
        ),
    [list.data],
  );
  const words = search.trim().toLowerCase();
  const shown = rates.filter(
    (rate) =>
      (group === ALL ||
        (group === NONE ? !rate.group : rate.group === group)) &&
      `${rate.name} ${rate.code}`.toLowerCase().includes(words),
  );
  const pages = Math.max(1, Math.ceil(shown.length / PAGE));
  const at = Math.min(page, pages - 1);
  const changed = rates.filter(
    (rate) =>
      rate.slug in draft && !samePrice(draft[rate.slug].trim(), rate.price),
  );
  const wrong = changed.some((rate) => !isPrice(draft[rate.slug]));

  const run = async (jobs: Parameters<typeof saveAll>[0]) => {
    setSaving({ done: 0, of: jobs.length });
    const failed = await saveAll(jobs, (done) =>
      setSaving({ done, of: jobs.length }),
    );
    // The beds, theatre and other pages show these prices too.
    await client.invalidateQueries();
    setSaving(null);
    if (failed.length < jobs.length)
      toast.success(t("rates_saved", { count: jobs.length - failed.length }));
    if (failed.length)
      toast.error(
        `${t("rates_not_saved", { count: failed.length })}: ${failed
          .slice(0, 3)
          .map(({ name, why }) => `${name} (${why})`)
          .join(", ")}`,
      );
    return failed;
  };

  const saveDraft = async () => {
    const failed = await run(
      changed.map((rate) => changeJob(facilityId, rate, draft[rate.slug])),
    );
    const names = new Set(failed.map((one) => one.name));
    setDraft((now) =>
      Object.fromEntries(
        changed
          .filter((rate) => names.has(rate.name))
          .map((rate) => [rate.slug, now[rate.slug]]),
      ),
    );
  };

  const download = () => {
    const url = URL.createObjectURL(
      new Blob(
        [
          toCsv(
            rates.map((rate) => ({
              Code: rate.code,
              Name: rate.name,
              Group: rate.group,
              Price: rate.price,
            })),
          ),
        ],
        { type: "text/csv;charset=utf-8" },
      ),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "rate-list.csv";
    link.click();
    URL.revokeObjectURL(url);
  };

  const read = async (chosen: File) => {
    const rows = fromCsv(await chosen.text());
    if (!rows) toast.error(t("rates_file_wrong"));
    else
      setPlan(
        planImport(
          rows,
          rates,
          groupList.map((one) => one.title),
        ),
      );
  };

  if (list.error) return <ErrorPage error={list.error} />;
  return (
    <div className="mx-auto max-w-5xl space-y-6 pt-4 pb-24 text-foreground">
      <PageHeadTitle title={t("rate_list")} />
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-3xl leading-9 font-bold tracking-tight">
            {t("rate_list")}
          </h1>
          <p className="max-w-2xl text-muted-foreground">
            {mayChange ? t("rate_list_about") : t("rate_list_look_only")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={download} disabled={!rates.length}>
            <Download aria-hidden="true" />
            {t("rates_download")}
          </Button>
          {mayChange && (
            <>
              <Button
                variant="outline"
                disabled={!list.data || !groups.data || !!saving}
                onClick={() => file.current?.click()}
              >
                <Upload aria-hidden="true" />
                {t("rates_upload")}
              </Button>
              <input
                ref={file}
                type="file"
                accept=".csv,text/csv"
                className="hidden"
                aria-label={t("rates_upload")}
                onChange={(event) => {
                  const chosen = event.target.files?.[0];
                  event.target.value = "";
                  if (chosen) void read(chosen);
                }}
              />
              <Button onClick={() => setAdding(true)}>
                <Plus aria-hidden="true" />
                {t("rate_add")}
              </Button>
            </>
          )}
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        <Input
          type="search"
          className="w-full sm:w-72"
          aria-label={t("rate_search")}
          placeholder={t("rate_search")}
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setPage(0);
          }}
        />
        <GroupChoice
          className="w-full sm:w-64!"
          value={group}
          first={{ [ALL]: t("rate_all_groups"), [NONE]: t("rate_no_group") }}
          groups={groupList.map((one) => one.title)}
          onChange={(value) => {
            setGroup(value);
            setPage(0);
          }}
        />
        <Link
          to="/facility/$facilityId/settings/charge_item_definitions"
          params={{ facilityId }}
          className={cn(buttonVariants({ variant: "link" }), "ms-auto")}
        >
          {t("rate_manage_groups")}
        </Link>
      </div>

      {!list.data ? (
        <TableSkeleton count={8} />
      ) : (
        <div className="overflow-x-auto rounded-lg border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("name")}</TableHead>
                <TableHead className="hidden sm:table-cell">
                  {t("rate_group")}
                </TableHead>
                <TableHead className="w-36 sm:w-44">{t("price")}</TableHead>
                <TableHead>
                  <span className="sr-only">{t("rate_more")}</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {shown.slice(at * PAGE, (at + 1) * PAGE).map((rate) => {
                const value = draft[rate.slug] ?? rate.price;
                const bad = value !== rate.price && !isPrice(value);
                return (
                  <TableRow key={rate.slug}>
                    <TableCell className="font-medium whitespace-normal">
                      {rate.name}
                      {Number(rate.onTop) > 0 && (
                        <Badge variant="outline" className="ms-2">
                          {t("rate_plus_gst", { rate: rate.onTop })}
                        </Badge>
                      )}
                      {Number(rate.inside) > 0 && (
                        <Badge variant="outline" className="ms-2">
                          {t("rate_with_gst", { rate: rate.inside })}
                        </Badge>
                      )}
                      <span className="block text-sm font-normal text-muted-foreground sm:hidden">
                        {rate.group}
                      </span>
                    </TableCell>
                    <TableCell className="hidden text-muted-foreground sm:table-cell">
                      {rate.group || "–"}
                    </TableCell>
                    <TableCell>
                      {mayChange ? (
                        <MonetaryAmountInput
                          aria-label={t("rate_price_of", { name: rate.name })}
                          aria-invalid={bad}
                          disabled={!!saving}
                          value={value}
                          className={cn(
                            !samePrice(value.trim(), rate.price) &&
                              "border-amber-500 bg-amber-50 text-amber-950",
                          )}
                          onChange={(event) =>
                            setDraft({
                              ...draft,
                              [rate.slug]: event.target.value,
                            })
                          }
                        />
                      ) : (
                        <MonetaryDisplay amount={rate.price} />
                      )}
                    </TableCell>
                    <TableCell className="text-end">
                      {mayChange && (
                        <Link
                          to="/facility/$facilityId/settings/charge_item_definitions/$slug/edit"
                          params={{ facilityId, slug: rate.slug }}
                          aria-label={`${t("rate_more")}: ${rate.name}`}
                          title={t("rate_more")}
                          className={cn(
                            buttonVariants({ variant: "ghost", size: "icon" }),
                          )}
                        >
                          <Settings2 aria-hidden="true" className="size-4" />
                        </Link>
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
          {!shown.length && (
            <p className="p-6 text-center text-muted-foreground">
              {t("rate_none_found")}
            </p>
          )}
        </div>
      )}
      {pages > 1 && (
        <div className="flex items-center justify-between gap-3 text-sm">
          <Button
            variant="outline"
            disabled={!at}
            onClick={() => setPage(at - 1)}
          >
            {t("previous")}
          </Button>
          <span>
            {t("rate_page", { page: at + 1, pages, count: shown.length })}
          </span>
          <Button
            variant="outline"
            disabled={at >= pages - 1}
            onClick={() => setPage(at + 1)}
          >
            {t("next")}
          </Button>
        </div>
      )}

      {(changed.length > 0 || saving) && (
        <div
          role="status"
          className="sticky bottom-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-card p-4 shadow-lg"
        >
          <span className="font-medium">
            {saving
              ? t("rates_saving", saving)
              : t("rates_changed", { count: changed.length })}
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              disabled={!!saving}
              onClick={() => setDraft({})}
            >
              {t("rates_undo")}
            </Button>
            <Button
              disabled={!!saving || wrong}
              onClick={() => void saveDraft()}
            >
              {t("rates_save")}
            </Button>
          </div>
        </div>
      )}

      {adding && (
        <AddRateDialog
          groups={groupList}
          onClose={() => setAdding(false)}
          onAdd={async (rate) =>
            !(
              await run([
                { name: rate.name, run: () => addRate(facilityId, rate) },
              ])
            ).length
          }
        />
      )}
      {plan && (
        <ImportDialog
          plan={plan}
          saving={!!saving}
          onClose={() => setPlan(null)}
          onApply={async () => {
            await run([
              ...plan.change.map(({ rate, price }) =>
                changeJob(facilityId, rate, price),
              ),
              ...plan.add.map((row) => ({
                name: row.Name,
                run: () =>
                  addRate(facilityId, {
                    name: row.Name,
                    price: row.Price,
                    group: groupList.find(
                      (one) =>
                        one.title.toLowerCase() === row.Group.toLowerCase(),
                    ),
                  }),
              })),
            ]);
            setPlan(null);
          }}
        />
      )}
    </div>
  );
}

function GroupChoice({
  id,
  value,
  first,
  groups,
  onChange,
  className,
}: {
  id?: string;
  value: string;
  first: Record<string, string>;
  groups: string[];
  onChange: (value: string) => void;
  className?: string;
}) {
  const { t } = useTranslation();
  const items: Record<string, string> = {
    ...first,
    ...Object.fromEntries(groups.map((name) => [name, name])),
  };
  return (
    <Select
      value={value}
      onValueChange={(next) => next && onChange(String(next))}
      items={items}
    >
      <SelectTrigger
        id={id}
        className={className}
        aria-label={id ? undefined : t("rate_group")}
      >
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {Object.entries(items).map(([key, text]) => (
          <SelectItem key={key} value={key}>
            {text}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function AddRateDialog({
  groups,
  onAdd,
  onClose,
}: {
  groups: ResourceCategoryRead[];
  onAdd: (rate: {
    name: string;
    price: string;
    group?: ResourceCategoryRead;
  }) => Promise<boolean>;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [name, setName] = useState("");
  const [price, setPrice] = useState("");
  const [group, setGroup] = useState(NONE);
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form
          className="space-y-4"
          onSubmit={async (event) => {
            event.preventDefault();
            setBusy(true);
            const saved = await onAdd({
              name,
              price: price.trim(),
              group: groups.find((one) => one.title === group),
            });
            setBusy(false);
            if (saved) onClose();
          }}
        >
          <DialogHeader>
            <DialogTitle>{t("rate_add")}</DialogTitle>
            <DialogDescription>{t("rate_add_about")}</DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="rate-name">{t("name")}</Label>
            <Input
              id="rate-name"
              maxLength={255}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="rate-group">{t("rate_group")}</Label>
            <GroupChoice
              id="rate-group"
              className="w-full"
              value={group}
              first={{ [NONE]: t("rate_no_group") }}
              groups={groups.map((one) => one.title)}
              onChange={setGroup}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="rate-price">{t("price")}</Label>
            <MonetaryAmountInput
              id="rate-price"
              value={price}
              onChange={(event) => setPrice(event.target.value)}
            />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("cancel")}
            </Button>
            <Button
              type="submit"
              disabled={busy || !name.trim() || !isPrice(price)}
            >
              {t("save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ImportDialog({
  plan,
  saving,
  onApply,
  onClose,
}: {
  plan: Plan<Rate>;
  saving: boolean;
  onApply: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const total = plan.change.length + plan.add.length;
  return (
    <Dialog open onOpenChange={(open) => !open && !saving && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t("rates_check_file")}</DialogTitle>
          <DialogDescription>{t("rates_check_file_about")}</DialogDescription>
        </DialogHeader>
        <ul className="space-y-1 text-sm">
          <li>{t("rates_file_change", { count: plan.change.length })}</li>
          <li>{t("rates_file_add", { count: plan.add.length })}</li>
          <li>{t("rates_file_same", { count: plan.same })}</li>
          {plan.wrong.length > 0 && (
            <li className="font-medium text-destructive">
              {t("rates_file_skip", { count: plan.wrong.length })}
            </li>
          )}
        </ul>
        {total > 0 && (
          <ul className="max-h-48 divide-y overflow-y-auto rounded-md border text-sm">
            {plan.change.map(({ rate, price }) => (
              <li
                key={rate.slug}
                className="flex justify-between gap-3 px-3 py-2"
              >
                <span>{rate.name}</span>
                <span className="whitespace-nowrap">
                  <MonetaryDisplay amount={rate.price} /> →{" "}
                  <MonetaryDisplay className="font-semibold" amount={price} />
                </span>
              </li>
            ))}
            {plan.add.map((row) => (
              <li
                key={row.Name}
                className="flex justify-between gap-3 px-3 py-2"
              >
                <span>
                  {row.Name} <Badge variant="blue">{t("rate_new")}</Badge>
                </span>
                <MonetaryDisplay className="font-semibold" amount={row.Price} />
              </li>
            ))}
          </ul>
        )}
        {plan.wrong.length > 0 && (
          <ul className="max-h-40 divide-y overflow-y-auto rounded-md border text-sm">
            {plan.wrong.map((row) => (
              <li key={row.line} className="px-3 py-2">
                {t("rates_file_line", { line: row.line })}
                {row.name && `, ${row.name}`}: {t(row.why)}
              </li>
            ))}
          </ul>
        )}
        <DialogFooter>
          <Button variant="outline" disabled={saving} onClick={onClose}>
            {t("cancel")}
          </Button>
          <Button disabled={saving || !total} onClick={onApply}>
            {t("rates_file_apply", { count: total })}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
