import { createFinSightClient } from "@finsight/contracts";
import type { components } from "@finsight/contracts";

type Live = components["schemas"]["LiveResponse"];
type Ready = components["schemas"]["ReadyResponse"];
type ApiError = components["schemas"]["ErrorResponse"];
export type Dependency = keyof Ready["checks"];
const dependencies: Dependency[] = ["postgresql", "redis", "s3"];
export type Probe = {
  state: "up" | "dependency-down" | "unreachable" | "invalid" | "http-error";
  requestId: string | null;
  unavailable?: Dependency[];
};
export type SystemHealth = { live: Probe; ready: Probe; checks: Record<Dependency, Probe>; checkedAt: string };

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}
function liveBody(value: unknown): value is Live {
  return record(value) && value.status === "alive";
}
function readyBody(value: unknown): value is Ready {
  return record(value) && value.status === "ready"
    && record(value.checks) && Object.keys(value.checks).length === dependencies.length
    && dependencies.every(name => (value.checks as Record<string, unknown>)[name] === "up");
}
function dependencyError(value: unknown): value is ApiError {
  return record(value) && value.code === "DEPENDENCY_UNAVAILABLE"
    && typeof value.message === "string" && typeof value.request_id === "string"
    && Array.isArray(value.details) && value.details.length > 0
    && new Set(value.details).size === value.details.length
    && value.details.every(detail => dependencies.some(name => detail === `${name}_unavailable`));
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
        return { state: "dependency-down", requestId: id,
          unavailable: dependencies.filter(name => error.details.includes(`${name}_unavailable`)) };
      }
      return { state: "http-error", requestId: id };
    } catch (error) {
      return { state: error instanceof SyntaxError ? "invalid" : "unreachable", requestId: null };
    }
  }
  const [live, ready] = await Promise.all([probe("/health/live"), probe("/health/ready")]);
  const checks = Object.fromEntries(dependencies.map(name => [name,
    ready.state === "up" ? { state: "up", requestId: ready.requestId }
      : ready.state === "dependency-down" ? { state: ready.unavailable?.includes(name) ? "dependency-down" : "up", requestId: ready.requestId }
        : { state: ready.state, requestId: ready.requestId },
  ])) as Record<Dependency, Probe>;
  return { live, ready, checks, checkedAt: new Date().toISOString() };
}
