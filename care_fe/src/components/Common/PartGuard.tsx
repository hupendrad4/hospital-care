import { Outlet } from "@tanstack/react-router";
import { LockKeyhole } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";

import { MessagePage } from "@/components/ErrorPages/DefaultErrorPage";

import { offPartOfPage, useIsOff } from "@/features";
import { usePathname } from "@/lib/router/location";
import { goBack } from "@/Utils/utils";

/** The page, or a friendly word when its part is not switched on for this hospital. */
export function PartGuard() {
  useIsOff();
  const { t } = useTranslation();
  const part = offPartOfPage(usePathname());
  if (!part) return <Outlet />;
  return (
    <MessagePage
      icon={LockKeyhole}
      title={t("part_off_title", { part: t(`part__${part}`) })}
      message={t("part_off_message")}
    >
      <Button onClick={() => goBack("/")}>{t("go_back")}</Button>
    </MessagePage>
  );
}
