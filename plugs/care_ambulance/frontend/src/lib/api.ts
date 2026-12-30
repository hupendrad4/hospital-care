import type { Context } from "react";

declare global {
  interface Window {
    CARE_API_URL?: string;
    /** CARE's wording for a failed request, in the person's language. */
    careErrorText?: (status: number | undefined, body?: unknown) => string;
    AuthUserContext?: Context<{ user?: { id?: string } } | null>;
  }
}

export class ApiError extends Error {
  /** Stops CARE's global handler from showing a second message. */
  readonly silent = true;
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** CARE reports errors as {detail}, or {errors: [{msg, loc?}]} with msg nested. */
export function errorMessage(body: unknown): string | null {
  if (typeof body === "string") return body.replace(/^Value error, /, "");
  if (Array.isArray(body))
    return body.map(errorMessage).filter(Boolean).slice(0, 3).join("; ") || null;
  if (!body || typeof body !== "object") return null;
  const value = body as Record<string, unknown>;
  if ("detail" in value) return errorMessage(value.detail);
  if ("errors" in value) return errorMessage(value.errors);
  if ("msg" in value) {
    const message = errorMessage(value.msg);
    const field = Array.isArray(value.loc) ? value.loc.at(-1) : undefined;
    return field ? `${String(field).replaceAll("_", " ")}: ${message}` : message;
  }
  return null;
}

async function send(
  path: string,
  options: { method?: string; body?: unknown; signal?: AbortSignal } = {},
) {
  // CARE's own requests use this address and this token.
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
  }).catch((error) => {
    if (options.signal?.aborted) throw error;
    throw new ApiError(
      0,
      window.careErrorText?.(undefined) ?? "Cannot reach the hospital server",
    );
  });
  if (response.ok) return response;
  const body = await response.json().catch(() => null);
  throw new ApiError(
    response.status,
    window.careErrorText?.(response.status, body) ??
        errorMessage(body) ??
        `Request failed (${response.status})`,
  );
}

export async function request<T>(...args: Parameters<typeof send>): Promise<T> {
  return (await (await send(...args)).json().catch(() => null)) as T;
}

/** A plain link cannot send the sign-in token, so fetch the file and save it. */
export async function download(path: string, name: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await (await send(path)).blob());
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

export const ambulancePath = (facilityId: string, path: string) =>
  `/api/care_ambulance/facility/${encodeURIComponent(facilityId)}/${path}`;
