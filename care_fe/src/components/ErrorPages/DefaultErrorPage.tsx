import {
  CircleAlert,
  FileQuestion,
  Lock,
  type LucideIcon,
  WifiOff,
} from "lucide-react";
import { type ReactNode, useEffect } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";

import { NetworkError } from "@/Utils/request/errorText";
import { HTTPError } from "@/Utils/request/types";

interface MessagePageProps {
  icon: LucideIcon;
  title: string;
  message: string;
  children: ReactNode;
}

/** A full page that says what happened, and has a button for what to do. */
export function MessagePage({
  icon: Icon,
  title,
  message,
  children,
}: MessagePageProps) {
  useEffect(() => {
    toast.dismiss();
  }, []);
  return (
    <div
      role="alert"
      className="flex min-h-[70vh] w-full flex-col items-center justify-center rounded-lg bg-white p-6 text-center"
    >
      <div className="flex size-20 items-center justify-center rounded-full bg-primary-100 text-primary-800">
        <Icon className="size-10" aria-hidden="true" />
      </div>
      <h1 className="mt-6 text-2xl font-bold text-gray-950">{title}</h1>
      <p className="mt-2 max-w-md text-base text-gray-700">{message}</p>
      <div className="mt-8 flex w-full max-w-md flex-col justify-center gap-3 sm:flex-row">
        {children}
      </div>
    </div>
  );
}

interface ErrorPageProps {
  forError?: "PAGE_NOT_FOUND" | "PAGE_LOAD_ERROR";
  /** Why the page's record did not load. Decides what the page says. */
  error?: Error | null;
}

function describe(forError: ErrorPageProps["forError"], error?: Error | null) {
  if (error instanceof NetworkError) {
    return { icon: WifiOff, title: "no_connection", retry: true };
  }
  if (error instanceof HTTPError && error.status === 403) {
    return { icon: Lock, title: "no_access" };
  }
  if (error instanceof HTTPError && error.status === 404) {
    return { icon: FileQuestion, title: "record_not_found" };
  }
  if (error || forError === "PAGE_LOAD_ERROR") {
    return {
      icon: CircleAlert,
      title: "page_load_error",
      message: "could_not_load_page",
      retry: true,
    };
  }
  return {
    icon: FileQuestion,
    title: "page_not_found",
    message: "404_message",
  };
}

export default function ErrorPage({
  forError = "PAGE_NOT_FOUND",
  error,
}: ErrorPageProps) {
  const { t } = useTranslation();
  const { icon, title, message, retry } = describe(forError, error);

  return (
    <MessagePage
      icon={icon}
      title={t(title)}
      message={error?.message || t(message ?? "could_not_load_page")}
    >
      {retry ? (
        <Button
          variant="primary"
          size="lg"
          onClick={() => window.location.reload()}
        >
          {t("try_again")}
        </Button>
      ) : (
        window.history.length > 1 && (
          <Button
            variant="outline"
            size="lg"
            onClick={() => window.history.back()}
          >
            {t("go_back")}
          </Button>
        )
      )}
      <Button
        variant={retry ? "outline" : "primary"}
        size="lg"
        // A fresh load, so that nothing broken is kept.
        onClick={() => window.location.assign("/")}
      >
        {t("go_to_home")}
      </Button>
    </MessagePage>
  );
}
