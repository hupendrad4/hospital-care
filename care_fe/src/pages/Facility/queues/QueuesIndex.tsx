import { useMutation, useQuery } from "@tanstack/react-query";
import { useAtom } from "jotai";
import {
  CheckIcon,
  MoreVertical,
  Notebook,
  Pencil,
  Plus,
  Settings,
} from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { EmptyState } from "@/components/ui/empty-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import Page from "@/components/Common/Page";
import { CardListSkeleton } from "@/components/Common/SkeletonLoading";

import useFilters from "@/hooks/useFilters";
import { queueListSearch } from "@/lib/router/search/queues";

import query from "@/Utils/request/query";
import useAuthUser from "@/hooks/useAuthUser";
import { HrefLink } from "@/lib/router/HrefLink";
import { SchedulableResourceType } from "@/types/scheduling/schedule";
import scheduleApi from "@/types/scheduling/scheduleApi";
import { TokenQueueRead } from "@/types/tokens/tokenQueue/tokenQueue";
import tokenQueueApi from "@/types/tokens/tokenQueue/tokenQueueApi";
import {
  TokenSubQueueRead,
  TokenSubQueueStatus,
} from "@/types/tokens/tokenSubQueue/tokenSubQueue";
import tokenSubQueueApi from "@/types/tokens/tokenSubQueue/tokenSubQueueApi";
import { UserReadMinimal } from "@/types/user/user";

import CareIcon from "@/CAREUI/icons/CareIcon";
import mutate from "@/Utils/request/mutate";
import queryClient from "@/Utils/request/queryClient";
import { dateQueryString } from "@/Utils/utils";
import { queuePractitionerAtom } from "@/atoms/queuePractitionerAtom";
import { PractitionerSelector } from "@/pages/Appointments/components/PractitionerSelector";
import { parseISO } from "date-fns";
import dayjs from "dayjs";
import ManageServicePointSheet from "./ManageServicePointSheet";
import QueueFormSheet from "./QueueFormSheet";
import SubQueueFormSheet from "./SubQueueFormSheet";

import { ButtonHrefLink } from "@/components/Common/ButtonHrefLink";
import { getQueueBoardPath } from "./utils";

interface QueueRowProps {
  queue: TokenQueueRead;
  facilityId: string;
  resourceType: SchedulableResourceType;
  resourceId: string;
  index: number;
}

function QueueRow({
  queue,
  facilityId,
  resourceType,
  resourceId,
  index,
}: QueueRowProps) {
  const { t } = useTranslation();
  const [editOpen, setEditOpen] = useState(false);
  const queueLink = getQueueBoardPath({
    facilityId,
    resourceType,
    resourceId,
    queueId: queue.id,
    tab: "ongoing",
  });

  const { mutate: setPrimary } = useMutation({
    mutationFn: mutate(tokenQueueApi.setPrimary, {
      pathParams: { facility_id: facilityId, id: queue.id },
    }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["tokenQueues", facilityId],
      });
    },
  });

  return (
    <TableRow className="hover:bg-gray-200">
      <TableCell className="font-medium text-gray-700 w-12 border-r border-gray-200 bg-white">
        {index + 1}
      </TableCell>
      <TableCell className="border-r border-gray-200 bg-white">
        <div className="flex items-center gap-2 justify-between">
          <div className="flex items-center gap-2">
            <HrefLink href={queueLink} className="font-medium underline">
              {queue.name === "System Generated"
                ? t("primary_queue")
                : queue.name}
            </HrefLink>
            {queue.is_primary && (
              <Badge
                variant="secondary"
                className="text-xs bg-purple-100 text-purple-800"
              >
                {t("primary")}
              </Badge>
            )}
          </div>
          <ButtonHrefLink
            variant="outline"
            size="sm"
            className="h-7 px-3 text-xs border-gray-300 bg-white text-gray-700 hover:bg-gray-50"
            href={queueLink}
          >
            {t("open")}
          </ButtonHrefLink>
        </div>
      </TableCell>
      <TableCell className="border-r border-gray-200 bg-white">
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            className="h-7 px-3 text-xs bg-green-100 text-green-700 border-green-200 hover:bg-green-200"
          >
            {t("active")}
          </Button>
        </div>
      </TableCell>
      <TableCell className="w-12 border-r border-gray-200 bg-white rounded-r-md">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="sm" className="h-8 w-8 p-0">
              <MoreVertical className="size-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="border border-gray-200">
            <DropdownMenuItem asChild>
              <HrefLink href={queueLink} className="flex items-center gap-2">
                <Notebook className="size-4 mr-2" />
                {t("open_queue_board")}
              </HrefLink>
            </DropdownMenuItem>
            <DropdownMenuItem onSelect={() => setEditOpen(true)}>
              <Pencil className="size-4 mr-2" />
              {t("edit_queue_name")}
            </DropdownMenuItem>
            <DropdownMenuItem
              onClick={() => setPrimary({})}
              disabled={queue.is_primary}
            >
              <CheckIcon className="size-4 mr-2" />
              {t("set_as_primary")}
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <QueueFormSheet
          facilityId={facilityId}
          resourceType={resourceType}
          resourceId={resourceId}
          queueId={queue.id}
          open={editOpen}
          onOpenChange={setEditOpen}
        />
      </TableCell>
    </TableRow>
  );
}

interface SubQueueCardProps {
  subQueue: TokenSubQueueRead;
}

function SubQueueCard({ subQueue }: SubQueueCardProps) {
  const { t } = useTranslation();

  return (
    <Card className="hover:shadow-md transition-all bg-gray-50 duration-200 border-gray-200 shadow-none rounded-sm">
      <CardContent className="py-1 px-2">
        <div className="flex items-center justify-between gap-3">
          <h3 className="min-w-0 flex-1 wrap-break-word font-medium text-base text-gray-900">
            {subQueue.name}
          </h3>

          <Badge
            variant={
              subQueue.status === TokenSubQueueStatus.ACTIVE
                ? "primary"
                : "outline"
            }
            className="shrink-0 text-xs"
          >
            {t(subQueue.status)}
          </Badge>
        </div>
      </CardContent>
    </Card>
  );
}

export default function QueuesIndex({
  facilityId,
  resourceType,
  resourceId,
}: {
  facilityId: string;
  resourceType: SchedulableResourceType;
  resourceId?: string;
}) {
  const { t } = useTranslation();
  const { qParams, updateQuery, Pagination, resultsPerPage } = useFilters({
    schema: queueListSearch,
  });

  const { id: currentUserId } = useAuthUser();
  const [cachedPractitionerId, setCachedPractitionerId] = useAtom(
    queuePractitionerAtom(facilityId),
  );

  // Fetch available users for practitioner resource type
  const { data: availableUsersData, isLoading: usersLoading } = useQuery({
    queryKey: ["availableUsers", facilityId],
    queryFn: query(scheduleApi.appointments.availableUsers, {
      pathParams: { facilityId },
    }),
    enabled: resourceType === SchedulableResourceType.Practitioner,
  });

  const availableUsers = availableUsersData?.users || [];

  // The page shows one doctor at a time, so it opens on one instead of empty.
  // Priority: URL param > prop > last doctor opened > current user > first doctor.
  // The last three count only if that doctor still has a schedule here.
  const defaultPractitionerId =
    [cachedPractitionerId, currentUserId].find((id) =>
      availableUsers.some((user) => user.id === id),
    ) || availableUsers[0]?.id;
  const effectiveResourceId =
    qParams.resource_id ||
    resourceId ||
    (resourceType === SchedulableResourceType.Practitioner
      ? defaultPractitionerId
      : "") ||
    "";
  const title =
    resourceType === SchedulableResourceType.Practitioner
      ? t("queues")
      : t("token_queues");

  // Find the selected practitioner
  const selectedPractitioner = availableUsers.find(
    (user) => user.id === effectiveResourceId,
  );
  const needsPractitionerSelection =
    resourceType === SchedulableResourceType.Practitioner &&
    !selectedPractitioner &&
    !usersLoading;

  // Set default date to today if no date is specified
  useEffect(() => {
    if (!qParams.date) {
      const today = new Date();
      updateQuery({ date: dateQueryString(today) });
    }
  }, [qParams.date, updateQuery]);

  // Handle date filter
  const handleDateChange = (date: Date | undefined) => {
    if (date) {
      updateQuery({ date: dateQueryString(date) });
    } else {
      updateQuery({ date: undefined });
    }
  };

  // Handle resource selection
  const handleResourceChange = (users: UserReadMinimal[]) => {
    const userId = users[0]?.id;
    updateQuery({ resource_id: userId });
    if (resourceType === SchedulableResourceType.Practitioner && userId) {
      setCachedPractitionerId(userId);
    }
  };

  const canQueryQueues =
    resourceType !== SchedulableResourceType.Practitioner ||
    !!effectiveResourceId;

  // Fetch queues with all query parameters
  const { data: queuesResponse, isLoading: queuesLoading } = useQuery({
    queryKey: ["tokenQueues", facilityId, effectiveResourceId, qParams],
    queryFn: query(tokenQueueApi.list, {
      pathParams: { facility_id: facilityId },
      queryParams: {
        resource_type: resourceType,
        resource_id: effectiveResourceId,
        date: qParams.date,
        limit: resultsPerPage,
        offset: ((qParams.page || 1) - 1) * resultsPerPage,
      },
    }),
    enabled: canQueryQueues,
  });

  // Fetch sub-queues (service points)
  const { data: subQueuesResponse, isLoading: subQueuesLoading } = useQuery({
    queryKey: ["tokenSubQueues", facilityId, effectiveResourceId],
    queryFn: query(tokenSubQueueApi.list, {
      pathParams: { facility_id: facilityId },
      queryParams: {
        resource_type: resourceType,
        resource_id: effectiveResourceId,
      },
    }),
    enabled: canQueryQueues,
  });

  const queues = queuesResponse?.results || [];
  const subQueues = subQueuesResponse?.results || [];
  const isPast = dayjs(qParams.date).isBefore(dayjs(), "day");

  return (
    <Page title={title} hideTitleOnPage>
      <div className="container mx-auto space-y-4">
        <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-gray-950">
              {title}
            </h1>
            <p className="text-sm text-gray-600">
              {t("token_queues_description")}
            </p>
          </div>
        </div>
        {/* Header Section - Date, Practitioner, Create Queue */}
        <div className="flex flex-wrap gap-4 items-end bg-white p-4 rounded-lg border border-gray-200 shadow-sm">
          {/* Date Filter */}
          <div className="flex flex-col gap-2 flex-1 lg:flex-initial">
            <label className="text-sm font-medium text-gray-700">
              {t("date")}
            </label>
            <DatePicker
              date={qParams.date ? parseISO(qParams.date) : undefined}
              onChange={handleDateChange}
            />
          </div>

          {/* Resource Picker - Only show for Practitioner resource type */}
          {resourceType === SchedulableResourceType.Practitioner && (
            <div className="flex flex-col gap-2 flex-1 lg:flex-initial">
              <label className="text-sm font-medium text-gray-700">
                {t("selected_practitioner")}
              </label>
              <PractitionerSelector
                facilityId={facilityId}
                selected={selectedPractitioner ? [selectedPractitioner] : []}
                onSelect={handleResourceChange}
                multiple={false}
              />
            </div>
          )}

          {/* Create Queue Button */}
          <div className="w-full flex justify-center lg:w-auto lg:ml-auto">
            <QueueFormSheet
              facilityId={facilityId}
              resourceType={resourceType}
              resourceId={effectiveResourceId}
              initialDate={qParams.date ? parseISO(qParams.date) : undefined}
              trigger={
                <Button
                  size="sm"
                  className="font-bold"
                  disabled={isPast || !effectiveResourceId}
                >
                  <Plus className="size-4 mr-2" />
                  {t("create_queue")}
                </Button>
              }
            />
          </div>
        </div>

        {/* Main Content - Two Column Layout */}
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-8">
          {/* Queues Section - Takes up 2/3 of the width */}
          <div className="xl:col-span-2">
            {queuesLoading || (usersLoading && !canQueryQueues) ? (
              <div className="space-y-3">
                <CardListSkeleton count={3} />
              </div>
            ) : needsPractitionerSelection ? (
              <EmptyState
                icon={
                  <CareIcon icon="l-user" className="text-primary size-6" />
                }
                title={t("select_practitioner")}
                description={t("select_practitioner_to_view_queues")}
              />
            ) : queues.length === 0 ? (
              <EmptyState
                icon={
                  <CareIcon
                    icon="l-folder-open"
                    className="text-primary size-6"
                  />
                }
                title={t("no_queues_found")}
                description={t("no_queues_found_description")}
                action={
                  <QueueFormSheet
                    facilityId={facilityId}
                    resourceType={resourceType}
                    resourceId={effectiveResourceId}
                    initialDate={
                      qParams.date ? parseISO(qParams.date) : undefined
                    }
                    trigger={
                      <Button disabled={isPast}>
                        <Plus className="size-4 mr-2" />
                        {t("create_first_queue")}
                      </Button>
                    }
                  />
                }
              />
            ) : (
              <div className="overflow-hidden">
                <Table className="p-0">
                  <TableHeader className="bg-gray-100">
                    <TableRow className="rounded-md">
                      <TableHead className="w-12 border-r border-gray-200 text-gray-700">
                        #
                      </TableHead>
                      <TableHead className="border-r border-gray-200 text-gray-700">
                        {t("queue_title")}
                      </TableHead>
                      <TableHead className="w-16 border-r border-gray-200 text-gray-700">
                        {t("status")}
                      </TableHead>
                      <TableHead className="w-12 border-r border-gray-200 text-gray-700">
                        {t("settings")}
                      </TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {queues.map((queue, index) => (
                      <QueueRow
                        key={queue.id}
                        queue={queue}
                        facilityId={facilityId}
                        resourceType={resourceType}
                        resourceId={effectiveResourceId}
                        index={index}
                      />
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </div>

          {/* Service Points Section - Takes up 1/3 of the width */}
          {!needsPractitionerSelection && (
            <div className="bg-white rounded-lg border border-gray-200 p-2 shadow">
              <div className="flex items-center justify-between mb-6">
                <div className="flex items-center gap-3">
                  <div>
                    <div className="text-base font-medium text-gray-900">
                      {t("service_points")} - {subQueues.length}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {subQueues.length > 0 && (
                    <ManageServicePointSheet
                      facilityId={facilityId}
                      resourceType={resourceType}
                      resourceId={effectiveResourceId}
                      subQueues={subQueues}
                      trigger={
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-8 w-8 p-0"
                        >
                          <Settings className="size-4" />
                        </Button>
                      }
                    />
                  )}
                  <SubQueueFormSheet
                    facilityId={facilityId}
                    resourceType={resourceType}
                    resourceId={effectiveResourceId}
                    trigger={
                      <Button variant="ghost" size="sm" className="h-8 w-8 p-0">
                        <Plus className="size-4" />
                      </Button>
                    }
                  />
                </div>
              </div>

              {subQueuesLoading ? (
                <div className="space-y-3">
                  <CardListSkeleton count={4} />
                </div>
              ) : subQueues.length === 0 ? (
                <EmptyState
                  icon={
                    <CareIcon
                      icon="l-map-pin"
                      className="text-primary size-6"
                    />
                  }
                  title={t("no_service_points_found")}
                  description={t("no_service_points_found_description")}
                  action={
                    <SubQueueFormSheet
                      facilityId={facilityId}
                      resourceType={resourceType}
                      resourceId={effectiveResourceId}
                      trigger={
                        <Button>
                          <Plus className="size-4 mr-2" />
                          {t("add_first_service_point")}
                        </Button>
                      }
                    />
                  }
                />
              ) : (
                <div className="space-y-3">
                  {subQueues.map((subQueue) => (
                    <SubQueueCard key={subQueue.id} subQueue={subQueue} />
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Pagination for queues */}
        {queuesResponse && queuesResponse.count > resultsPerPage && (
          <div className="mt-8 flex justify-center">
            <Pagination totalCount={queuesResponse.count} />
          </div>
        )}
      </div>
    </Page>
  );
}
