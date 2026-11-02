import assert from "node:assert/strict";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { test } from "node:test";
import { createFinSightClient } from "@finsight/contracts";
import type { ApiError } from "@finsight/contracts";

test("typed fetch preserves success, error, request_id and HTTP status", async () => {
  const requestId = "123e4567-e89b-42d3-a456-426614174000";
  const server = createServer((request, response) => {
    response.setHeader("content-type", "application/json");
    response.setHeader("x-request-id", requestId);
    if (request.url === "/health/live") {
      response.end(JSON.stringify({ status: "alive" }));
    } else {
      const error: ApiError = { code: "DEPENDENCY_UNAVAILABLE", message: "Required service is unavailable.",
        request_id: requestId, details: ["postgresql_unavailable"] };
      response.writeHead(503);
      response.end(JSON.stringify(error));
    }
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address() as AddressInfo;
  try {
    const client = createFinSightClient(`http://127.0.0.1:${address.port}`);
    const live = await client.GET("/health/live");
    assert.deepEqual(live.data, { status: "alive" });
    assert.equal(live.error, undefined);
    assert.equal(live.response.status, 200);
    const ready = await client.GET("/health/ready");
    assert.equal(ready.data, undefined);
    assert.equal(ready.error?.code, "DEPENDENCY_UNAVAILABLE");
    assert.equal(ready.error?.request_id, ready.response.headers.get("x-request-id"));
    assert.equal(ready.response.status, 503);
  } finally {
    await new Promise<void>((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
  }
});

test("transport failures reject instead of pretending to be API success/errors", async () => {
  const client = createFinSightClient("http://127.0.0.1", {
    fetch: async () => { throw new TypeError("synthetic transport failure"); },
  });
  await assert.rejects(client.GET("/health/live"), /synthetic transport failure/);
});
