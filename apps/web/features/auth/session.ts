import type { components } from "@finsight/contracts";

export type Identity = components["schemas"]["IdentityResponse"];
export type Credentials = components["schemas"]["LoginRequest"];

const api = "/api/v1/auth";
export const sessionChannel = "finsight-session";

export class AuthError extends Error {
  constructor(readonly status: number, readonly retryAfter?: string | null) {
    super("Authentication request failed");
  }
}

async function request(path: string, options: RequestInit = {}) {
  const response = await fetch(api + path, {
    ...options,
    // Bound session reads independently of the gateway's mutation timeout.
    ...(options.method === undefined ? { signal: AbortSignal.timeout(4_000) } : {}),
    cache: "no-store",
    credentials: "same-origin",
    redirect: "error",
  });
  if (!response.ok) throw new AuthError(response.status, response.headers.get("Retry-After"));
  return response;
}

function exclusive<T>(run: () => Promise<T>, signal?: AbortSignal) {
  if (!navigator.locks) throw new AuthError(0);
  // Even a 401 from /me clears the access cookie. Keep reads and mutations in one lock.
  return navigator.locks.request(sessionChannel, signal ? { signal } : {}, run);
}

async function csrf(): Promise<string> {
  const { csrf_token: token } = await (await request("/csrf")).json();
  if (typeof token !== "string" || !/^fsc1\.[a-zA-Z0-9_.-]{1,251}$/.test(token)) {
    throw new AuthError(502);
  }
  return token;
}

function post(path: string, token: string, credentials?: Credentials) {
  return request(path, {
    method: "POST",
    headers: {
      "X-CSRF-Token": token,
      ...(credentials ? { "Content-Type": "application/json" } : {}),
    },
    ...(credentials ? { body: JSON.stringify(credentials) } : {}),
  });
}

function isUnauthorized(error: unknown) {
  return error instanceof AuthError && error.status === 401;
}

export const roleLabels: Record<Identity["roles"][number], string> = {
  organization_admin: "Администратор организации",
  bank_analyst: "Банковский аналитик",
  branch_manager: "Руководитель филиала",
  viewer: "Наблюдатель",
};

async function identity(): Promise<Identity | null> {
  try {
    const value: Identity = await (await request("/me")).json();
    if (!value || typeof value.organization_id !== "string" || typeof value.user_id !== "string" ||
      typeof value.authorization_version !== "number" || !Array.isArray(value.permissions) ||
      value.permissions.some(permission => typeof permission !== "string") ||
      !Array.isArray(value.roles) || value.roles.some(role => !Object.hasOwn(roleLabels, role))) {
      throw new AuthError(502);
    }
    return value;
  } catch (error) {
    if (isUnauthorized(error)) return null;
    throw error;
  }
}

async function refreshIdentity() {
  const current = await identity();
  if (current) return current;
  const token = await csrf();
  if (!token.startsWith("fsc1.s.")) return null;
  try {
    await post("/refresh", token);
  } catch (error) {
    if (isUnauthorized(error)) return null;
    throw error;
  }
  return identity();
}

export function currentIdentity() {
  return exclusive(refreshIdentity);
}

/** Use the same lock for a fresh identity, optional CSRF and the caller's request. */
export function withCurrentIdentity<T>(
  run: (current: Identity | null, getCsrf: () => Promise<string>) => Promise<T>,
  signal?: AbortSignal,
) {
  return exclusive(async () => {
    signal?.throwIfAborted();
    return run(await refreshIdentity(), csrf);
  }, signal);
}

function announceSessionChange() {
  if (typeof BroadcastChannel === "undefined") return;
  const channel = new BroadcastChannel(sessionChannel);
  channel.postMessage("changed");
  channel.close();
}

export function signIn(credentials: Credentials) {
  return exclusive(async () => {
    await post("/login", await csrf(), credentials);
    announceSessionChange();
  });
}

export function signOut() {
  return exclusive(async () => {
    try {
      await post("/logout", await csrf());
    } catch (error) {
      if (!isUnauthorized(error)) throw error;
    }
    announceSessionChange();
  });
}

export function authMessage(error: unknown): string {
  if (error instanceof AuthError) {
    if (error.status === 401) return "Проверьте код организации, email и пароль";
    if (error.status === 422) return "Проверьте формат полей входа";
    if (error.status === 403) return "Запрос отклонён. Повторите действие";
    if (error.status === 0) return "Откройте FinSight в браузере с поддержкой Web Locks";
    if (error.status === 429) {
      const seconds = Number(error.retryAfter);
      return Number.isInteger(seconds) && seconds > 0 && seconds <= 900
        ? `Слишком много запросов. Повторите через ${seconds} сек.`
        : "Слишком много запросов. Попробуйте позже";
    }
  }
  return "Сервис входа недоступен. Попробуйте ещё раз";
}
