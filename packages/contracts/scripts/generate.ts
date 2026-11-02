import { spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import openapiTS, { astToString } from "openapi-typescript";

const root = resolve(import.meta.dirname, "../../..");
const check = process.argv.slice(2).includes("--check");
if (process.argv.slice(2).some((value) => value !== "--check")) {
  throw new Error("Only --check is supported");
}
const exported = spawnSync("uv", ["run", "--locked", "--directory", "apps/api", "python", "-m", "app.export_openapi"],
  { cwd: root, encoding: "utf8", timeout: 60_000, maxBuffer: 8 * 1024 * 1024 });
if (exported.error || exported.status !== 0) {
  throw new Error("OpenAPI export failed; run the documented export command to inspect the environment");
}
const schema: unknown = JSON.parse(exported.stdout);
function requireLocalReferences(value: unknown): void {
  if (value !== null && typeof value === "object") {
    for (const [key, child] of Object.entries(value)) {
      if (key === "$ref" && (typeof child !== "string" || !child.startsWith("#/"))) {
        throw new Error("Only local OpenAPI references are supported by this offline pipeline");
      }
      requireLocalReferences(child);
    }
  }
}
requireLocalReferences(schema);
const schemaText = JSON.stringify(schema, null, 2) + "\n";
const generated = await openapiTS(schemaText, { alphabetize: true, defaultNonNullable: false });
const types = "/** Generated from FastAPI. Do not edit; run pnpm contracts:generate. */\n" + astToString(generated);
const outputs = new Map([
  ["packages/contracts/openapi.json", schemaText],
  ["packages/contracts/src/generated/schema.ts", types],
]);
const stale: string[] = [];
for (const [relative, content] of outputs) {
  const path = resolve(root, relative);
  if (check) {
    let actual: string | undefined;
    try { actual = readFileSync(path, "utf8"); } catch { /* Missing output is drift. */ }
    if (actual !== content) stale.push(relative);
  } else {
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, content, "utf8");
  }
}
if (stale.length) {
  console.error("Generated contracts are out of date: " + stale.join(", "));
  console.error("Run pnpm contracts:generate and review the schema/type diff.");
  process.exitCode = 1;
} else {
  console.log(check ? "Generated contracts match FastAPI." : "Generated OpenAPI and TypeScript contracts.");
}
