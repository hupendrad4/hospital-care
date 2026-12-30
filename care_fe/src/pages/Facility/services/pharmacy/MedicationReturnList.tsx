import { useQuery } from "@tanstack/react-query";
import { Box, Eye } from "lucide-react";
import { useTranslation } from "react-i18next";

import Page from "@/components/Common/Page";
import { TableSkeleton } from "@/components/Common/SkeletonLoading";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/Common/Table";
import { PatientIdentifierFilter } from "@/components/Patient/PatientIdentifierFilter";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

import useFilters from "@/hooks/useFilters";
import { medicationReturnListSearch } from "@/lib/router/search/pharmacy";

import query from "@/Utils/request/query";
import { formatDateTime } from "@/Utils/utils";

import { ButtonLink } from "@/components/Common/ButtonLink";
import { CreateMedicationReturnSheet } from "@/pages/Facility/services/pharmacy/CreateMedicationReturnSheet";
import {
  DELIVERY_ORDER_STATUS_COLORS,
  DeliveryOrderRetrieve,
  DeliveryOrderStatus,
} from "@/types/inventory/deliveryOrder/deliveryOrder";
import deliveryOrderApi from "@/types/inventory/deliveryOrder/deliveryOrderApi";

interface Props {
  facilityId: string;
  locationId: string;
}

const STATUS_TABS = [
  { value: "all", label: "all" },
  { value: DeliveryOrderStatus.draft, label: "draft" },
  { value: DeliveryOrderStatus.pending, label: "pending" },
  { value: DeliveryOrderStatus.completed, label: "completed" },
  { value: DeliveryOrderStatus.abandoned, label: "abandoned" },
] as const;

export default function MedicationReturnList({
  facilityId,
  locationId,
}: Props) {
  const { t } = useTranslation();

  const { qParams, updateQuery, Pagination, resultsPerPage } = useFilters({
    schema: medicationReturnListSearch,
    limit: 14,
  });

  const currentStatus = qParams.status || "all";

  const { data: response, isLoading } = useQuery({
    queryKey: ["medicationReturns", locationId, qParams],
    queryFn: query.debounced(deliveryOrderApi.listDeliveryOrder, {
      pathParams: { facilityId: facilityId },
      queryParams: {
        destination: locationId,
        limit: resultsPerPage,
        offset: ((qParams.page ?? 1) - 1) * resultsPerPage,
        status: currentStatus !== "all" ? currentStatus : undefined,
        patient_return: true, // Medication returns always have a patient
        patient: qParams.patient_external_id,
      },
    }),
  });

  const orders = response?.results || [];

  return (
    <Page title={t("medication_return")} hideTitleOnPage>
      <div className="space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-gray-950">
              {t("medication_return")}
            </h1>
            <p className="text-sm text-gray-600">
              {t("medication_return_description")}
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <CreateMedicationReturnSheet
              facilityId={facilityId}
              locationId={locationId}
            />
          </div>
        </div>

        <div className="rounded-lg border border-gray-200 bg-white p-4 shadow-sm">
          {/* Status Tabs */}
          <Tabs
            value={currentStatus}
            onValueChange={(value) => updateQuery({ status: value, page: 1 })}
            className="w-full"
          >
            <div className="w-full overflow-x-auto">
              <TabsList
                variant="line"
                className="justify-evenly sm:justify-start"
              >
                {STATUS_TABS.map((tab) => (
                  <TabsTrigger key={tab.value} value={tab.value}>
                    {t(tab.label)}
                  </TabsTrigger>
                ))}
              </TabsList>
            </div>
          </Tabs>

          {/* Patient Identifier Filter */}
          <div className="mt-4 flex flex-col items-start gap-2 md:flex-row">
            <div className="w-full md:w-auto">
              <PatientIdentifierFilter
                onSelect={(patientId, patientName) =>
                  updateQuery({
                    patient_external_id: patientId,
                    patient_name: patientName,
                    page: 1,
                  })
                }
                className="w-full md:w-96"
                patientId={qParams.patient_external_id}
                patientName={qParams.patient_name}
              />
            </div>
          </div>
        </div>

        {/* Table */}
        <div>
          <MedicationReturnTable
            deliveries={orders}
            isLoading={isLoading}
            facilityId={facilityId}
            locationId={locationId}
          />
        </div>

        <div className="flex justify-center">
          <Pagination totalCount={response?.count || 0} />
        </div>
      </div>
    </Page>
  );
}

interface TableProps {
  deliveries: DeliveryOrderRetrieve[];
  isLoading: boolean;
  facilityId: string;
  locationId: string;
}

function MedicationReturnTable({
  deliveries,
  isLoading,
  facilityId,
  locationId,
}: TableProps) {
  const { t } = useTranslation();

  if (isLoading) {
    return <TableSkeleton count={5} />;
  }

  if (deliveries.length === 0) {
    return (
      <EmptyState
        icon={<Box className="text-primary size-5" />}
        title={t("no_medication_returns_found")}
        description={t("no_medication_returns_found_description")}
      />
    );
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>{t("name")}</TableHead>
          <TableHead>{t("patient")}</TableHead>
          <TableHead>{t("return_to")}</TableHead>
          <TableHead>{t("created_on")}</TableHead>
          <TableHead>{t("status")}</TableHead>
          <TableHead className="w-28">{t("actions")}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {deliveries.map((delivery: DeliveryOrderRetrieve) => (
          <TableRow key={delivery.id}>
            <TableCell className="font-medium">{delivery.name}</TableCell>
            <TableCell>{delivery.patient?.name}</TableCell>
            <TableCell>{delivery.destination.name}</TableCell>
            <TableCell className="text-sm text-gray-600">
              {formatDateTime(delivery.created_date)}
            </TableCell>
            <TableCell>
              <Badge variant={DELIVERY_ORDER_STATUS_COLORS[delivery.status]}>
                {t(delivery.status)}
              </Badge>
            </TableCell>
            <TableCell>
              <ButtonLink
                variant="outline"
                size="sm"
                to="/facility/$facilityId/locations/$locationId/medication_return/order/$deliveryOrderId"
                params={{
                  facilityId,
                  locationId,
                  deliveryOrderId: delivery.id,
                }}
              >
                <Eye className="mr-1 size-4" />
                {t("view")}
              </ButtonLink>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
