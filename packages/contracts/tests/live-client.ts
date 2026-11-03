// Read-only smoke of the built public workspace export against an owned local API.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createFinSightClient } from "@finsight/contracts";

const target = process.env.FINSIGHT_API_URL;
const expected = process.env.FINSIGHT_SMOKE_READY;
if (!target || (expected !== "up" && expected !== "down")) {
  throw new Error("Set FINSIGHT_API_URL and FINSIGHT_SMOKE_READY=up|down for the live check");
}
const base = new URL(target);
assert.equal(base.protocol, "http:");
assert.ok(["127.0.0.1", "localhost", "[::1]"].includes(base.hostname), "This smoke is local-only");
assert.equal(base.username + base.password + base.search + base.hash, "");
assert.equal(base.pathname, "/", "Use the API origin, not an /api/v1 prefix");
const client = createFinSightClient(base.origin);
const live = await client.GET("/health/live", { signal: AbortSignal.timeout(5000) });
assert.equal(live.response.status, 200);
assert.deepEqual(live.data, { status: "alive" });
assert.equal(live.error, undefined);
assert.match(live.response.headers.get("x-request-id") ?? "", /^[0-9a-f-]{36}$/);
const ready = await client.GET("/health/ready", { signal: AbortSignal.timeout(7000) });
if (expected === "up") {
  assert.equal(ready.response.status, 200);
  assert.deepEqual(ready.data, { status: "ready", checks: { postgresql: "up", redis: "up", s3: "up" } });
  assert.equal(ready.error, undefined);
} else {
  assert.equal(ready.response.status, 503);
  assert.equal(ready.data, undefined);
  assert.ok(ready.error);
  assert.equal(ready.error.code, "DEPENDENCY_UNAVAILABLE");
  assert.deepEqual(ready.error.details, ["postgresql_unavailable"]);
  assert.equal(ready.error.request_id, ready.response.headers.get("x-request-id"));
}
const response = await fetch(new URL("/api/v1/openapi.json", base), { signal: AbortSignal.timeout(5000) });
assert.equal(response.status, 200);
assert.deepEqual(await response.json(), JSON.parse(readFileSync(new URL("../openapi.json", import.meta.url), "utf8")));
console.log(JSON.stringify({ live: live.response.status, ready: ready.response.status, served_schema_matches: true }));
