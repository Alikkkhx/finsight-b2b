import assert from "node:assert/strict";
import { test } from "node:test";
import { readHealth } from "../features/system-status/read-health.ts";
import { apiOrigin } from "../lib/server-config.ts";

const id = "123e4567-e89b-42d3-a456-426614174000";
function json(body: unknown, status = 200, requestId = id) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", "x-request-id": requestId } });
}
test("runtime validation rejects missing checks and misleading successful bodies", async () => {
  for (const body of [null, [], {}, { status: "ready", checks: {} }, { status: "ready", checks: { postgresql: "down" } }]) {
    const result = await readHealth("http://127.0.0.1:8000", async () => json(body));
    assert.equal(result.live.state, "invalid");
    assert.equal(result.ready.state, "invalid");
  }
});
test("runtime validation requires a valid server correlation header", async () => {
  const result = await readHealth("http://127.0.0.1:8000", async () => json({ status: "alive" }, 200, "private-invalid-header"));
  assert.equal(result.live.state, "invalid");
  assert.equal(result.live.requestId, null);
});
test("non-JSON responses are protocol failures, not healthy or confirmed DB outages", async () => {
  const result = await readHealth("http://127.0.0.1:8000", async () => new Response("<html>private-upstream-body</html>"));
  assert.equal(result.live.state, "invalid");
  assert.equal(result.ready.state, "invalid");
  assert.ok(!JSON.stringify(result).includes("private-upstream-body"));
});
test("typed client preserves a confirmed DB outage without forwarding raw messages", async () => {
  const result = await readHealth("http://127.0.0.1:8000", async (request) => {
    assert.ok(request instanceof Request);
    assert.equal(request.cache, "no-store");
    assert.equal(request.redirect, "error");
    assert.equal(request.headers.has("cookie"), false);
    assert.equal(request.headers.has("authorization"), false);
    return new URL(request.url).pathname === "/health/live" ? json({ status: "alive" })
      : json({ code: "DEPENDENCY_UNAVAILABLE", message: "private-upstream-message", request_id: id, details: ["postgresql_unavailable"] }, 503);
  });
  assert.equal(result.live.state, "up");
  assert.equal(result.ready.state, "dependency-down");
  assert.equal(result.ready.requestId, id);
  assert.ok(!JSON.stringify(result).includes("private-upstream-message"));
});
test("mismatched error correlation cannot confirm a dependency outage", async () => {
  const result = await readHealth("http://127.0.0.1:8000", async () => json({ code: "DEPENDENCY_UNAVAILABLE", message: "safe", request_id: "wrong", details: ["postgresql_unavailable"] }, 503));
  assert.equal(result.ready.state, "http-error");
});
test("transport/abort failure leaves DB availability unknown", async () => {
  const result = await readHealth("http://127.0.0.1:8000", async () => { throw new DOMException("private-network-detail", "TimeoutError"); });
  assert.deepEqual(result.live, { state: "unreachable", requestId: null });
  assert.deepEqual(result.ready, { state: "unreachable", requestId: null });
  for (const check of Object.values(result.checks)) assert.equal(check.state, "unreachable");
  assert.ok(!JSON.stringify(result).includes("private-network-detail"));
});

test("readiness requires all three capabilities and preserves individual failures", async () => {
  const healthy = await readHealth("http://127.0.0.1:8000", async request => {
    assert.ok(request instanceof Request);
    return new URL(request.url).pathname === "/health/live" ? json({ status: "alive" })
      : json({ status: "ready", checks: { postgresql: "up", redis: "up", s3: "up" } });
  });
  assert.equal(healthy.ready.state, "up");
  assert.ok(Object.values(healthy.checks).every(check => check.state === "up"));
  const partial = await readHealth("http://127.0.0.1:8000", async () =>
    json({ code: "DEPENDENCY_UNAVAILABLE", message: "safe", request_id: id,
      details: ["redis_unavailable", "s3_unavailable"] }, 503));
  assert.equal(partial.checks.postgresql.state, "up");
  assert.equal(partial.checks.redis.state, "dependency-down");
  assert.equal(partial.checks.s3.state, "dependency-down");
  for (const details of [["redis_unavailable", "redis_unavailable"], ["unknown_unavailable"]]) {
    const invalid = await readHealth("http://127.0.0.1:8000", async () =>
      json({ code: "DEPENDENCY_UNAVAILABLE", message: "safe", request_id: id, details }, 503));
    assert.equal(invalid.ready.state, "http-error");
    assert.ok(Object.values(invalid.checks).every(check => check.state === "http-error"));
  }
});

test("Compose origin is opt-in and cannot select arbitrary internal hosts", () => {
  assert.equal(apiOrigin("http://api:8000", "compose"), "http://api:8000");
  assert.throws(() => apiOrigin("http://api:8000"));
  for (const origin of ["http://127.0.0.1:8000", "http://api:9000", "http://redis:6379", "http://api:8000/private"]) {
    assert.throws(() => apiOrigin(origin, "compose"));
  }
  assert.throws(() => apiOrigin(undefined, "production"));
});
test("only explicit loopback HTTP origins are accepted and rejected values stay private", () => {
  assert.equal(apiOrigin(undefined), "http://127.0.0.1:8000");
  assert.equal(apiOrigin("http://[::1]:9000/"), "http://[::1]:9000");
  for (const url of ["http://example.com", "http://127.0.0.1.example.com", "http://localhost:8000", "https://127.0.0.1", "http://127.0.0.1/api/v1", "http://secret:pass@127.0.0.1", "http://127.0.0.1/?secret=x", "http://127.0.0.1/#private", ""]) {
    assert.throws(() => apiOrigin(url), (error: unknown) => error instanceof Error
      && error.message.startsWith("Invalid FINSIGHT_API_URL:") && (!url || !error.message.includes(url)));
  }
});
