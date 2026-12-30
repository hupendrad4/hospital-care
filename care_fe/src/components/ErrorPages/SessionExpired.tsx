import { LogIn } from "lucide-react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";

import { MessagePage } from "@/components/ErrorPages/DefaultErrorPage";

import { useAuthContext } from "@/hooks/useAuthUser";

export default function SessionExpired() {
  const { endSessionKeepingDrafts } = useAuthContext();
  const { t } = useTranslation();

  return (
    <div className="fixed inset-0 flex items-center bg-white">
      <MessagePage
        icon={LogIn}
        title={t("session_expired")}
        message={t("session_expired_message")}
      >
        <Button
          type="button"
          variant="primary"
          size="lg"
          // Drafts survive this button on purpose: the fill page flushed the
          // in-progress answers to its local draft on unmount, and this is
          // the path back to the login form that recovers them.
          onClick={() => void endSessionKeepingDrafts()}
        >
          {t("log_in_again")}
        </Button>
      </MessagePage>
    </div>
  );
}
