import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileFromUrl } from "@redocly/openapi-core";

test("Redocly's patched minimatch import preserves header URL matching", async () => {
  let calls = 0;
  const result = await readFileFromUrl("https://example.invalid/schema.json", {
    headers: [
      { matches: "https://example.invalid/*.json", name: "x-protocol", value: "matched" },
      { matches: "example.invalid/*.json", name: "x-host", value: "matched" },
      { matches: "other.invalid/**", name: "x-other", value: "must-not-match" },
    ],
    customFetch: async (_url: string, options?: RequestInit) => {
      calls++;
      assert.deepEqual(options?.headers, { "x-protocol": "matched", "x-host": "matched" });
      return new Response("{}", { headers: { "content-type": "application/json" } });
    },
  });
  assert.equal(calls, 1);
  assert.equal(result.body, "{}");
});
