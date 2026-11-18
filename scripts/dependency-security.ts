/** Audit every dependency; attest the temporary, fail-closed picomatch source patch. */
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, readdirSync, realpathSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

export const ADVISORY = "GHSA-fc5q-39xc-vjpf";
export const REVIEW_BEFORE = "2026-12-02T00:00:00Z";
const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const DIGESTS: Readonly<Record<string, string>> = {
  "2.3.2": "a763b8a98c78bedbaacfaa27c4f3463e51b9b0c9a377ec4e01b00a959bd336fc",
  "4.0.7": "f5dba2c8b787ca0782a00e0e395f0ea746c0142bb44f7d604d04492a2db86bc0",
};

function record(value: unknown): Record<string, unknown> {
  assert(value !== null && typeof value === "object" && !Array.isArray(value), "Invalid audit/graph object");
  return value as Record<string, unknown>;
}

export function packagePaths(tree: unknown): string[] {
  assert(Array.isArray(tree), "Invalid dependency graph");
  const paths = new Set<string>();
  function visit(value: unknown): void {
    const node = record(value);
    for (const field of ["dependencies", "devDependencies", "optionalDependencies"]) {
      if (node[field] === undefined) continue;
      for (const [name, child] of Object.entries(record(node[field]))) {
        const dependency = record(child);
        if (name === "picomatch") {
          assert.equal(typeof dependency.path, "string", "Missing installed package path");
          paths.add(realpathSync(dependency.path as string));
        }
        visit(dependency);
      }
    }
  }
  for (const node of tree) visit(node);
  return [...paths].sort();
}

export function verifyPackage(path: string): string {
  const identity = record(JSON.parse(readFileSync(join(path, "package.json"), "utf8")));
  assert.equal(identity.name, "picomatch");
  assert.equal(typeof identity.version, "string");
  const version = identity.version as string;
  assert(Object.hasOwn(DIGESTS, version), "Unreviewed picomatch version");
  // Fingerprint every JS entry point and helper, not merely the patch marker.
  const files = [...readdirSync(path).filter((name) => name.endsWith(".js")), ...readdirSync(join(path, "lib"))
    .filter((name) => name.endsWith(".js")).map((name) => `lib/${name}`)].sort();
  const hash = createHash("sha256");
  for (const file of files) {
    hash.update(`${file}\0`);
    hash.update(readFileSync(join(path, file)));
    hash.update("\0");
  }
  assert.equal(hash.digest("hex"), DIGESTS[version], "Missing or modified picomatch mitigation");
  return version;
}

export function checkAudit(value: unknown, versions: ReadonlySet<string>, now = Date.now()): number {
  const audit = record(value);
  assert.equal(audit.error, undefined, "Audit service error");
  const advisories = Object.values(record(audit.advisories));
  const counts = record(record(audit.metadata).vulnerabilities);
  const severities = ["info", "low", "moderate", "high", "critical"];
  assert.deepEqual(Object.keys(counts).sort(), [...severities].sort(), "Unknown audit severity counters");
  let total = 0;
  for (const severity of severities) {
    const count = counts[severity];
    assert(typeof count === "number" && Number.isSafeInteger(count) && count >= 0, "Invalid vulnerability count");
    assert.equal(count, advisories.filter((item) => record(item).severity === severity).length,
      "Audit findings/count mismatch");
    total += count;
  }
  assert.equal(total, advisories.length, "Unknown advisory severity");
  for (const item of advisories) {
    const advisory = record(item);
    assert.equal(advisory.github_advisory_id, ADVISORY, "Unremediated dependency advisory");
    assert.equal(advisory.module_name, "picomatch");
    assert.equal(advisory.severity, "high");
    assert.equal(advisory.vulnerable_versions, "<=4.0.7", "Advisory scope changed; review required");
    assert.equal(advisory.patched_versions, null, "Official fix available; replace the temporary patch");
    assert.equal(advisory.patched_versions_unpublished, true);
    assert(Number.isFinite(now) && now < Date.parse(REVIEW_BEFORE), "Temporary mitigation review is overdue");
    assert(Array.isArray(advisory.findings) && advisory.findings.length > 0, "Missing advisory findings");
    for (const item of advisory.findings) {
      const finding = record(item);
      assert.equal(finding.dev, true, "The temporary policy covers development dependencies only");
      assert(typeof finding.version === "string" && versions.has(finding.version), "Unverified affected version");
      assert(Array.isArray(finding.paths) && finding.paths.length > 0, "Missing advisory paths");
      assert(finding.paths.every((path: unknown) => typeof path === "string" && path.endsWith(">picomatch")),
        "Unexpected advisory path");
    }
  }
  return advisories.length;
}

function pnpm(args: string[]): { status: number; value: unknown } {
  const configuredEntry = process.env.npm_execpath;
  assert(configuredEntry, "Run via the pinned pnpm script");
  // npm global installs expose /usr/local/bin/pnpm as a symlink without an extension.
  const entry = realpathSync(configuredEntry);
  assert(/pnpm\.(?:[cm]?js)$/.test(entry), "Run via the pinned pnpm script");
  const result = spawnSync(process.execPath, [entry, ...args], {
    cwd: ROOT, encoding: "utf8", timeout: 120_000, maxBuffer: 16 * 1024 * 1024,
    windowsHide: true,
  });
  assert.equal(result.error, undefined, "Dependency audit/graph process failed");
  assert(result.status === 0 || (args[0] === "audit" && result.status === 1), "Dependency command failed");
  return { status: result.status, value: JSON.parse(result.stdout) as unknown };
}

export function probePackage(path: string): void {
  const result = spawnSync(process.execPath, [join(ROOT, "scripts/tests/picomatch-probe.ts"), path], {
    cwd: ROOT, encoding: "utf8", timeout: 10_000, maxBuffer: 1024 * 1024, windowsHide: true,
  });
  assert.equal(result.error, undefined, "Picomatch security probe timed out or failed to start");
  assert.equal(result.status, 0, `Picomatch security probe failed: ${result.stderr}`);
  assert.equal(result.stdout.trim(), "picomatch policy and ordinary globs verified");
}

function verifyInstalled(): { versions: Set<string>; copies: number } {
  const installed = pnpm(["list", "picomatch", "--depth", "Infinity", "--json"]);
  const production = pnpm(["list", "picomatch", "--prod", "--depth", "Infinity", "--json"]);
  assert.equal(packagePaths(production.value).length, 0, "Picomatch entered the production dependency graph");
  const paths = packagePaths(installed.value);
  const versions = new Set(paths.map(verifyPackage));
  assert.deepEqual([...versions].sort(), Object.keys(DIGESTS).sort(), "Installed mitigation coverage changed");
  for (const path of paths) probePackage(path);
  return { versions, copies: paths.length };
}

function main(): void {
  if (process.argv[2] === "--verify-only") {
    const { copies } = verifyInstalled();
    console.log(`Verified exact picomatch source and isolated probes for ${copies} installed copies.`);
    return;
  }
  assert.equal(process.argv[2], undefined, "Unknown dependency gate option");
  const directory = join(ROOT, ".local/validation");
  mkdirSync(directory, { recursive: true });
  const reportPath = join(directory, "dependency-advisories.json");
  writeFileSync(reportPath, JSON.stringify({ complete: false, gate_passed: false }));
  const { versions, copies } = verifyInstalled();
  const audit = pnpm(["audit", "--json"]);
  writeFileSync(join(directory, "npm-audit.json"), JSON.stringify(audit.value, null, 2) + "\n");
  const findings = checkAudit(audit.value, versions);
  assert.equal(audit.status, findings === 0 ? 0 : 1, "Audit status/findings mismatch");
  writeFileSync(reportPath, JSON.stringify({
    complete: true, gate_passed: true, registry_findings: findings,
    source_remediations: [{ advisory: ADVISORY, policy: "reject-all-repeated-extglobs",
      versions: [...versions].sort(), installed_copies: copies, production_copies: 0,
      source_sha256_verified: true, isolated_probes_passed: true, review_before: REVIEW_BEFORE }],
  }, null, 2) + "\n");
  console.log(`Dependency gate passed: ${findings} registry finding(s); exact source mitigation verified; full audit retained.`);
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) main();
