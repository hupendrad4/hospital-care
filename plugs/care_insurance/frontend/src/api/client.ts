import type { Context } from "react";

declare global {
  interface Window {
    CARE_API_URL?: string;
    /** CARE's wording for a failed request, in the person's language. */
    careErrorText?: (status: number | undefined, body?: unknown) => string;
    AuthUserContext?: Context<{ user?: { id?: string } } | null>;
  }
}

/** `silent` stops CARE showing a second message; each screen shows its own. */
export class RequestError extends Error {
  readonly silent: boolean;
  constructor(value: unknown, status: number) {
    super(
      globalThis.window?.careErrorText?.(status || undefined, value) ??
        errorMessage(value, status),
    );
    this.silent = status !== 401;
  }
}

/** The message in any of the error shapes CARE returns. */
export function errorMessage(value: unknown, status: number): string {
  if (status === 423)
    return "Someone else is changing this account. Try again in a moment.";
  const text = findMessage(value);
  return text ? text.slice(0, 500) : `Request failed (${status})`;
}

function findMessage(value: unknown): string {
  if (typeof value === "string") return value;
  if (Array.isArray(value))
    return value.map(findMessage).filter(Boolean).slice(0, 3).join("; ");
  if (value && typeof value === "object") {
    const { errors, detail, msg, loc, ...rest } = value as Record<
      string,
      unknown
    >;
    const own = findMessage(errors ?? detail ?? msg);
    const field = Array.isArray(loc) ? loc.join(" ").replaceAll("_", " ") : "";
    if (own) return field ? `${field}: ${own}` : own;
    return findMessage(Object.values(rest));
  }
  return "";
}

export async function request<T>(
  path: string,
  options: { method?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  if (!/^\/api\/(care_insurance|v1)\//.test(path) || path.includes(".."))
    throw new Error("Unsupported CARE API path");
  const url = new URL(path, window.CARE_API_URL || window.location.origin);
  const headers = new Headers({ Accept: "application/json" });
  const token = window.localStorage.getItem("care_access_token");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body !== undefined)
    headers.set("Content-Type", "application/json");
  const response = await fetch(url, {
    method: options.method ?? "GET",
    headers,
    signal: options.signal,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    cache: "no-store",
  }).catch((error) => {
    if (options.signal?.aborted) throw error;
    throw new RequestError(null, 0);
  });
  const result: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new RequestError(result, response.status);
  return result as T;
}

export const insurancePath = (facilityId: string, path: string) =>
  `/api/care_insurance/facility/${encodeURIComponent(facilityId)}/${path}`;

export function withQuery(
  path: string,
  params: Record<string, string | number | undefined>,
) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params))
    if (value !== undefined && value !== "") search.set(key, String(value));
  return search.size ? `${path}?${search}` : path;
}
