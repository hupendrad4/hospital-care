import { useQuery } from "@tanstack/react-query";
import {
  ArrowUpRight,
  CalendarDays,
  HeartPulse,
  RotateCcw,
  Search,
  Stethoscope,
  UserPlus,
  Wrench,
  X,
} from "lucide-react";
import { Trans, useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardTitle,
} from "@/components/ui/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

import Page from "@/components/Common/Page";

import useAuthUser from "@/hooks/useAuthUser";
import { useDefaultEncounterClass } from "@/hooks/useDefaultEncounterClass";
import { usePluginLinks } from "@/hooks/usePluginLinks";
import useUserPreferences from "@/hooks/useUserPreferences";

import { getPermissions } from "@/common/Permissions";

import { PLUGIN_Component } from "@/PluginEngine";
import {
  DashboardLinkContext,
  processCustomDashboardLinks,
} from "@/Utils/dashboardLinks";
import query from "@/Utils/request/query";
import { formatName } from "@/Utils/utils";
import { usePermissions } from "@/context/PermissionContext";
import { useIsOff } from "@/features";
import { HrefLink } from "@/lib/router/HrefLink";
import facilityApi from "@/types/facility/facilityApi";
import careConfig from "@careConfig";

function isExternalLink(href: string) {
  try {
    return (
      new URL(href, window.location.origin).origin !== window.location.origin
    );
  } catch {
    return false;
  }
}

interface FacilityOverviewProps {
  facilityId: string;
}

export function FacilityOverview({ facilityId }: FacilityOverviewProps) {
  const { t } = useTranslation();
  const user = useAuthUser();
  const hour = new Date().getHours();
  const greeting =
    hour < 12
      ? "overview_greeting_morning"
      : hour < 18
        ? "overview_greeting_afternoon"
        : "overview_greeting_evening";
  const { hasPermission } = usePermissions();
  const isOff = useIsOff();
  const { customLinks, resetCustomLinks, removeCustomLink } =
    useUserPreferences({ facilityId });
  const { defaultClass: defaultEncounterClass } = useDefaultEncounterClass();

  const { data: facilityData } = useQuery({
    queryKey: ["facility", facilityId],
    queryFn: query(facilityApi.get, {
      pathParams: { facilityId },
    }),
  });

  const {
    canViewAppointments,
    canWriteAppointment,
    canCreatePatient,
    canListEncounters,
    canReadHealthcareService,
  } = getPermissions(hasPermission, facilityData?.permissions ?? []);

  // What this person may open, as large buttons. Icons and names match the menu.
  const base = `/facility/${facilityId}`;
  const pluginLinks = usePluginLinks().map(({ name, url, icon, first }) => ({
    title: name,
    icon,
    href: `${base}/${url}`,
    first,
  }));
  const tiles = [
    ...pluginLinks.filter(({ first }) => first),
    ...[
      {
        title: t("add_new_patient"),
        icon: <UserPlus />,
        href: `${base}/patient/create`,
        visible: canCreatePatient,
      },
      {
        title: t("search_patients"),
        icon: <Search />,
        href: `${base}/patients`,
        visible: canListEncounters || canWriteAppointment,
      },
      {
        title: t("appointments"),
        icon: <CalendarDays />,
        href: `${base}/appointments`,
        visible: canViewAppointments,
      },
      {
        title: t("all_encounters"),
        icon: <Stethoscope />,
        href: `${base}/encounters/patients/${defaultEncounterClass}`,
        visible: canListEncounters,
      },
      {
        title: t("services"),
        icon: <HeartPulse />,
        href: `${base}/services`,
        visible:
          canReadHealthcareService && !(isOff("lab") && isOff("pharmacy")),
      },
    ].filter(({ visible }) => visible),
    ...pluginLinks.filter(({ first }) => !first),
  ];

  const context: DashboardLinkContext = {
    facilityId,
    userId: user?.id,
    username: user?.username,
  };

  const customDashboardLinks = processCustomDashboardLinks(
    careConfig.customShortcuts,
    context,
  );

  const shortcuts = [
    ...tiles,
    ...customDashboardLinks
      .filter(({ visible }) => visible)
      .map((link) => ({ ...link, icon: <link.icon /> })),
  ];

  return (
    <Page title={t("overview")} hideTitleOnPage className="flex w-full">
      <div className="space-y-6 flex-1 min-w-0">
        <h1
          data-cy="facility-overview-greeting"
          className="text-xl leading-8 font-bold wrap-break-word text-soft-foreground"
        >
          <Trans
            i18nKey={greeting}
            values={{ name: formatName(user) }}
            components={{
              name: <span className="text-foreground" />,
              wave: <span aria-hidden="true" className="hidden" />,
            }}
          />
        </h1>

        {shortcuts.length > 0 && (
          <nav aria-label={t("quick_links")}>
            <ul className="grid grid-cols-[repeat(auto-fill,minmax(9.5rem,1fr))] gap-3">
              {shortcuts.map((shortcut) => (
                <li key={shortcut.href}>
                  <HrefLink
                    href={shortcut.href}
                    className="flex h-full min-h-28 flex-col items-center justify-center gap-2 rounded-lg border-2 border-strong-border bg-card p-3 text-center text-base leading-5 font-semibold text-foreground hover:border-primary hover:bg-primary-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring dark:hover:bg-primary-950 [&_svg]:size-9 [&_svg]:text-primary"
                  >
                    {shortcut.icon}
                    {shortcut.title}
                  </HrefLink>
                </li>
              ))}
            </ul>
          </nav>
        )}

        {facilityData && (
          <PLUGIN_Component
            __name="FacilityOverviewTop"
            facilityId={facilityId}
            permissions={facilityData.permissions}
          />
        )}

        {/* Pinned Links Section */}
        {customLinks.length > 0 && (
          <div className="group/pinned-links">
            <div className="flex items-center justify-between">
              <h2 className="text-base/9 font-semibold text-foreground">
                {t("pinned_links")}
              </h2>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-8 text-soft-foreground transition-all hover:text-muted-foreground focus-visible:opacity-100 data-[state=open]:opacity-100 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover/pinned-links:opacity-100"
                    aria-label={t("actions")}
                  >
                    <Wrench />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuItem onClick={() => resetCustomLinks()}>
                    <RotateCcw className="size-4" />
                    {t("reset_pinned_links")}
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {customLinks.map((link) => (
                <div key={link.link} className="relative group block h-full">
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => removeCustomLink(link.link)}
                    className="absolute -top-2 -right-2 z-10 size-6 rounded-full bg-muted-background p-0 text-soft-foreground shadow-sm transition-opacity hover:bg-red-100 hover:text-red-600 focus-visible:opacity-100 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover:opacity-100"
                    aria-label={t("remove")}
                  >
                    <X className="size-4" />
                  </Button>
                  <HrefLink
                    href={link.link}
                    {...(isExternalLink(link.link) && {
                      target: "_blank",
                      rel: "noopener noreferrer",
                    })}
                    className="block h-full rounded-xl ring-primary-400 ring-offset-2 transition-all duration-200 hover:ring-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-400 focus-visible:ring-offset-2"
                  >
                    <Card className="h-full rounded-xl border border-border bg-muted p-1">
                      <CardContent className="flex min-h-17 items-center justify-between gap-2 rounded-lg bg-card p-3 shadow-sm">
                        <div className="min-w-0 space-y-2">
                          {link.description && (
                            <CardDescription className="truncate text-sm font-medium text-soft-foreground">
                              {link.description}
                            </CardDescription>
                          )}
                          <CardTitle className="truncate text-base font-semibold leading-tight text-foreground">
                            {link.title}
                          </CardTitle>
                        </div>
                        <ArrowUpRight className="size-4 shrink-0 text-muted-foreground" />
                      </CardContent>
                    </Card>
                  </HrefLink>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </Page>
  );
}
