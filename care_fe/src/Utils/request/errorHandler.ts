import { t } from "i18next";
import { toast } from "sonner";

import {
  errorText,
  fieldLabel,
  validationText,
} from "@/Utils/request/errorText";
import { HTTPError } from "@/Utils/request/types";
import { navigate } from "@/lib/router/navigate";

export function handleHttpError(error: Error) {
  // Skip handling silent errors and AbortError
  if (("silent" in error && error.silent) || error.name === "AbortError") {
    return;
  }

  // A lost connection fails many requests at once. One `id` keeps one message.
  const show = (message: string) => toast.error(message, { id: message });

  if (!(error instanceof HTTPError)) {
    show(error.message || t("something_went_wrong"));
    return;
  }

  const cause = error.cause;

  if (isSessionExpired(cause)) {
    handleSessionExpired();
    return;
  }

  if (isBadRequest(error)) {
    const errors = (Array.isArray(cause) ? cause : [cause])
      .map((part) => part?.errors)
      .filter(isPydanticError)
      .flat();
    if (errors.length) {
      handlePydanticErrors(errors);
      return;
    }
  }

  show(errorText(error.status, cause));
}

function isSessionExpired(error: HTTPError["cause"]) {
  return (
    // If Authorization header is not valid
    error?.code === "token_not_valid" ||
    // If Authorization header is not provided
    error?.detail === "Authentication credentials were not provided."
  );
}

function handleSessionExpired() {
  if (!location.pathname.startsWith("/session-expired")) {
    navigate({ href: `/session-expired?redirect=${window.location.href}` });
  }
}

function isBadRequest(error: HTTPError) {
  return error.status === 400 || error.status === 406;
}

type PydanticError = {
  type: string;
  loc?: (string | number)[];
  msg: string | Record<string, string>;
  input?: unknown;
  url?: string;
};

function isPydanticError(errors: unknown): errors is PydanticError[] {
  return (
    Array.isArray(errors) &&
    errors.every(
      (error) => typeof error === "object" && error !== null && "type" in error,
    )
  );
}

function handlePydanticErrors(errors: PydanticError[]) {
  for (const { type, loc, msg } of errors) {
    const message = validationText(type, msg);
    const field = fieldLabel(loc);
    toast.error(field ?? message, {
      id: `${field}:${message}`,
      description: field && message,
      duration: 8000,
    });
  }
}
