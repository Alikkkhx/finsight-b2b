import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { ADVISORY, checkAudit, verifyPackage } from "../dependency-security.ts";

const now = Date.parse("2026-11-18T12:00:00Z");
const versions = new Set(["2.3.2", "4.0.7"]);
function fixture() {
  return {
    advisories: { one: { github_advisory_id: ADVISORY, module_name: "picomatch", severity: "high",
      vulnerable_versions: "<=4.0.7", patched_versions: null as string | null, patched_versions_unpublished: true,
      findings: [{ version: "4.0.7", dev: true, paths: ["apps__web>tinyglobby>picomatch"] }] } },
    metadata: { vulnerabilities: { info: 0, low: 0, moderate: 0, high: 1, critical: 0 } },
  };
}

test("recognizes only the reviewed advisory after source verification", () => {
  assert.equal(checkAudit(fixture(), versions, now), 1);
  assert.equal(checkAudit({ advisories: {}, metadata: { vulnerabilities:
    { info: 0, low: 0, moderate: 0, high: 0, critical: 0 } } }, versions, now), 0);
});

test("fails closed on new advisories, changed scope, runtime copies, versions and missing paths", () => {
  for (const modify of [
    (f: ReturnType<typeof fixture>) => { f.advisories.one.github_advisory_id = "GHSA-other"; },
    (f: ReturnType<typeof fixture>) => { f.advisories.one.module_name = "other"; },
    (f: ReturnType<typeof fixture>) => { f.advisories.one.vulnerable_versions = "*"; },
    (f: ReturnType<typeof fixture>) => { f.advisories.one.findings[0]!.dev = false; },
    (f: ReturnType<typeof fixture>) => { f.advisories.one.findings[0]!.version = "4.0.6"; },
    (f: ReturnType<typeof fixture>) => { f.advisories.one.findings[0]!.paths = []; },
    (f: ReturnType<typeof fixture>) => { f.advisories.one.patched_versions = ">=4.0.8"; },
    (f: ReturnType<typeof fixture>) => { f.metadata.vulnerabilities.high = 0; },
  ]) {
    const audit = fixture(); modify(audit);
    assert.throws(() => checkAudit(audit, versions, now));
  }
  assert.throws(() => checkAudit(fixture(), versions, Date.parse("2026-12-02T00:00:00Z")));
  for (const malformed of [{}, { error: "unavailable" }, null, [],
    { advisories: {}, metadata: { vulnerabilities: {} } },
    { advisories: {}, metadata: { vulnerabilities:
      { info: 0, low: 0, moderate: 0, high: 0, critical: 0, unknown: 1 } } },
  ]) assert.throws(() => checkAudit(malformed, versions, now));
});

test("an original or modified parser cannot pass source attestation", () => {
  const directory = mkdtempSync(join(tmpdir(), "finsight-picomatch-"));
  try {
    mkdirSync(join(directory, "lib"));
    writeFileSync(join(directory, "package.json"), JSON.stringify({ name: "picomatch", version: "4.0.7" }));
    writeFileSync(join(directory, "index.js"), "module.exports = require('./lib/parse');\n");
    // Even copying the marker without the guard is insufficient.
    writeFileSync(join(directory, "lib/parse.js"), `// ${ADVISORY}\nmodule.exports = () => true;\n`);
    assert.throws(() => verifyPackage(directory), /Missing or modified/);
    const identity = JSON.parse(readFileSync(join(directory, "package.json"), "utf8")) as { version: string };
    identity.version = "4.0.6";
    writeFileSync(join(directory, "package.json"), JSON.stringify(identity));
    assert.throws(() => verifyPackage(directory), /Unreviewed/);
  } finally { rmSync(directory, { recursive: true }); }
});
