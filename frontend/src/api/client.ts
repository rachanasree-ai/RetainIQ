/* The only place that talks to the API: adds the access token and renews it when it expires. */

const BASE = "/api/v1";

export class ApiError extends Error {
  readonly status: number;
  readonly details: unknown;

  constructor(status: number, message: string, details: unknown = null) {
    super(message);
    this.status = status;
    this.details = details;
  }
}

type QueryValue = string | number | null | undefined;
interface Options {
  query?: Record<string, QueryValue>;
  body?: unknown;
}

// Kept in memory only. In localStorage, any injected script could read it.
let accessToken: string | null = null;
let renewal: Promise<boolean> | null = null;
let onSessionEnd: () => void = () => {};

export function setSessionEndHandler(handler: () => void): void {
  onSessionEnd = handler;
}

export async function signIn(email: string, password: string): Promise<void> {
  const response = await send("POST", "/auth/login", { body: { email, password } });
  accessToken = ((await response.json()) as { access_token: string }).access_token;
}

export async function signOut(): Promise<void> {
  await send("POST", "/auth/logout");
  accessToken = null;
}

/** After a page reload the access token is gone, so the login cookie is used to get a new one. */
export async function hasSession(): Promise<boolean> {
  return accessToken !== null || renewSession();
}

/** Get a new access token from the login cookie. Returns false when nobody is signed in. */
export function renewSession(): Promise<boolean> {
  // Each refresh token works once, and using one twice ends the login. So calls within a tab
  // share one request, and the lock makes several tabs take turns.
  renewal ??= inTurn(async () => {
    try {
      const response = await send("POST", "/auth/refresh");
      accessToken = ((await response.json()) as { access_token: string }).access_token;
      return true;
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        accessToken = null;
        return false;
      }
      throw error;
    }
  }).finally(() => {
    renewal = null;
  });
  return renewal;
}

async function inTurn(task: () => Promise<boolean>): Promise<boolean> {
  if (!("locks" in navigator)) return task();
  return await navigator.locks.request("retainiq-session", task);
}

async function request(method: string, path: string, options: Options = {}): Promise<Response> {
  const usedToken = accessToken;
  try {
    return await send(method, path, options);
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error;
    // Another request may have renewed the token already.
    if (usedToken === accessToken && !(await renewSession())) {
      onSessionEnd();
      throw error;
    }
    return send(method, path, options);
  }
}

async function send(method: string, path: string, options: Options = {}): Promise<Response> {
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(options.query ?? {})) {
    if (value !== undefined && value !== null && value !== "") query.set(name, String(value));
  }
  const headers = new Headers();
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  let body: BodyInit | undefined;
  if (options.body instanceof FormData) {
    body = options.body;
  } else if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.body);
  }

  let response: Response;
  try {
    const search = query.size ? `?${query}` : "";
    response = await fetch(`${BASE}${path}${search}`, { method, headers, body });
  } catch {
    throw new ApiError(0, "Cannot reach the RetainIQ server. Check that it is running.");
  }
  if (!response.ok) throw await readError(response);
  return response;
}

async function readError(response: Response): Promise<ApiError> {
  const content = await response.json().catch(() => null);
  const error = (content as { error?: { message: string; details: unknown } } | null)?.error;
  if (error) return new ApiError(response.status, error.message, error.details);
  // The development server answers with an empty error when the API is not running.
  return new ApiError(response.status, "The RetainIQ server is not answering. Is it running?");
}

async function json<T>(method: string, path: string, options?: Options): Promise<T> {
  const response = await request(method, path, options);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const api = {
  get: <T>(path: string, query?: Options["query"]) => json<T>("GET", path, { query }),
  post: <T = void>(path: string, body?: unknown) => json<T>("POST", path, { body }),
  patch: <T>(path: string, body: unknown) => json<T>("PATCH", path, { body }),
  put: <T>(path: string, body: unknown) => json<T>("PUT", path, { body }),
  delete: (path: string) => json<void>("DELETE", path),
  download: async (path: string, query: Options["query"], fileName: string): Promise<void> => {
    const file = await (await request("GET", path, { query })).blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(file);
    link.download = fileName;
    link.click();
    URL.revokeObjectURL(link.href);
  },
};

/** Turn any error into text for the user, including which fields were wrong. */
export function describeError(error: unknown): string {
  if (!(error instanceof ApiError)) return "Something went wrong. Reload the page and try again.";
  if (!Array.isArray(error.details)) return error.message;
  const problems = (error.details as { field?: string; message?: string }[]).map((problem) => {
    const field = (problem.field ?? "").split(".").at(-1)?.replaceAll("_", " ");
    const text = (problem.message ?? "").replace("Value error, ", "");
    return field && field !== "body" ? `${field}: ${text}` : text;
  });
  return problems.join(". ") || error.message;
}
