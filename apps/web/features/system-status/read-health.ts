import { createFinSightClient } from "@finsight/contracts";
import type { components } from "@finsight/contracts";

type Live = components["schemas"]["LiveResponse"];
type Ready = components["schemas"]["ReadyResponse"];
type ApiError = components["schemas"]["ErrorResponse"];
export type Probe = {
  state: "up" | "dependency-down" | "unreachable" | "invalid" | "http-error";
  requestId: string | null;
};
export type SystemHealth = { live: Probe; ready: Probe; checkedAt: string };

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}
function liveBody(value: unknown): value is Live {
  return record(value) && value.status === "alive";
}
function readyBody(value: unknown): value is Ready {
  return record(value) && value.status === "ready"
    && record(value.checks) && value.checks.postgresql === "up";
}
function dependencyError(value: unknown): value is ApiError {
  return record(value) && value.code === "DEPENDENCY_UNAVAILABLE"
    && typeof value.message === "string" && typeof value.request_id === "string"
    && Array.isArray(value.details) && value.details.length === 1
    && value.details[0] === "postgresql_unavailable";
}
function requestId(response: Response): string | null {
  const value = response.headers.get("x-request-id");
  return value && /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value) ? value : null;
}

// Presentation states, not a second API DTO. Raw upstream messages/URLs never reach UI.
export async function readHealth(origin: string, transport: typeof fetch = fetch): Promise<SystemHealth> {
  const client = createFinSightClient(origin, { fetch: transport, cache: "no-store", redirect: "error" });
  async function probe(path: "/health/live" | "/health/ready"): Promise<Probe> {
    try {
      const { data, error, response } = await client.GET(path, { signal: AbortSignal.timeout(8000) });
      const id = requestId(response);
      if (response.status === 200) {
        const valid = path === "/health/live" ? liveBody(data) : readyBody(data);
        return { state: valid && id ? "up" : "invalid", requestId: id };
      }
      if (path === "/health/ready" && response.status === 503 && dependencyError(error)
        && id && error.request_id === id) {
        return { state: "dependency-down", requestId: id };
      }
      return { state: "http-error", requestId: id };
    } catch (error) {
      return { state: error instanceof SyntaxError ? "invalid" : "unreachable", requestId: null };
    }
  }
  const [live, ready] = await Promise.all([probe("/health/live"), probe("/health/ready")]);
  return { live, ready, checkedAt: new Date().toISOString() };
}
