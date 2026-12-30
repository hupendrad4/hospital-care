import i18n, { t } from "i18next";

/** The request never reached the server: no internet, or the server is off. */
export class NetworkError extends Error {
  constructor(cause: unknown) {
    super(errorText(undefined), { cause });
    this.name = "NetworkError";
  }
}

// What Django and CARE answer when nobody wrote a message for the person.
const GENERIC =
  /matches the given query|^not found\.?$|do(es)? not have permission|^(the )?user (cannot|can't|does not|is not)|^permission denied\.?$|^cannot (access|read|list|view|update|create)\b/i;

/** The first sentence found in any of the error shapes that CARE returns. */
export function findMessage(value: unknown): string | undefined {
  if (typeof value === "string") {
    const text = value.replace(/^Value error, /, "").trim();
    // A web page, not a message.
    return text && !text.startsWith("<") ? text.slice(0, 300) : undefined;
  }
  if (Array.isArray(value)) {
    const texts = value.map(findMessage).filter(Boolean);
    return [...new Set(texts)].slice(0, 3).join("\n") || undefined;
  }
  if (!value || typeof value !== "object") return undefined;
  const { errors, detail, msg, loc, type, error, message, ...rest } =
    value as Record<string, unknown>;
  if (typeof type === "string" && msg) {
    const text = validationText(type, msg);
    const field = fieldLabel(loc);
    return field ? `${field}: ${text}` : text;
  }
  return (
    findMessage(errors ?? detail ?? msg ?? error ?? message) ??
    findMessage(Object.values(rest))
  );
}

/** "phone_number" in the place where the server found a problem → its label. */
export function fieldLabel(loc: unknown): string | undefined {
  if (!Array.isArray(loc)) return undefined;
  const name = loc.filter((part) => typeof part === "string").at(-1);
  if (!name) return undefined;
  if (i18n.exists(name)) return t(name);
  const words = name.replaceAll("_", " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Rewrites the checks whose own words are meant for programmers. */
export function validationText(type: string, msg: unknown): string {
  if (type === "missing") return t("error_field_missing");
  if (/^(enum|literal_error)$|_(type|parsing)$|^uuid/.test(type)) {
    return t("error_field_wrong");
  }
  return findMessage(msg) ?? t("error_field_wrong");
}

/**
 * What to tell the person when a request fails: what happened and what to do.
 * `status` is undefined when the server could not be reached. `body` is the
 * server's answer; its own message is used when it was written for people.
 *
 * Add-ons call this as `window.careErrorText`.
 */
export function errorText(status: number | undefined, body?: unknown): string {
  if (status === undefined) return t("error_no_connection");
  if (status >= 502 && status <= 504) return t("error_server_away");
  if (status >= 500) return t("error_server");

  const message = findMessage(body);
  const own = message && !GENERIC.test(message) ? message : undefined;
  switch (status) {
    case 401:
      return own && !/token|credentials were not/i.test(own)
        ? own
        : t("error_signed_out");
    case 403:
      return own ?? t("error_no_permission");
    case 404:
      return own ?? t("error_record_not_found");
    case 413:
      return t("file_too_large");
    case 423:
      return t("error_busy");
    case 429:
      return t("error_too_many");
    default:
      return own ?? t("something_went_wrong");
  }
}

declare global {
  interface Window {
    careErrorText?: typeof errorText;
  }
}
window.careErrorText = errorText;
