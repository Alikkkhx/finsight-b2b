/** Run out of process: an unsafe regular expression must not hang the test runner. */
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { join } from "node:path";

type Options = Record<string, unknown>;
type Picomatch = {
  (pattern: string, options?: Options): (input: string) => boolean;
  isMatch(input: string, pattern: string, options?: Options): boolean;
  makeRe(pattern: string, options?: Options): RegExp;
  parse(pattern: string, options?: Options): unknown;
};
const path = process.argv[2];
assert(path, "Package path required");
const pm = createRequire(import.meta.url)(join(path, "index.js")) as Picomatch;
const patterns = [
  "+(*)", "+(*a)", "*(*a)", "+(*)b", "+(a*)b", "+(a*b)", "*(a*b)c",
  "+(*.js)x", "+(?*)", "+([a-z]*)", "+(@(*a))", "+(@(*)a)", "*(@(a*))b",
  "+(*a|b)", "+(!(a))", "+(abc)", "*(abc)", "src/+(*a).ts",
];
for (const options of [
  {}, { dot: true }, { windows: true }, { bash: true }, { nocase: true },
  { capture: true }, { maxExtglobRecursion: false }, { fastpaths: false }, { regex: true },
]) {
  for (const pattern of patterns) {
    for (const call of [
      () => pm(pattern, options)("a".repeat(50_000) + "/!"),
      () => pm.isMatch("a".repeat(50_000) + "/!", pattern, options),
      () => pm.makeRe(pattern, options),
      () => pm.parse(pattern, options),
    ]) assert.throws(call, { name: "SyntaxError", message: "Repeated extglobs are disabled (GHSA-fc5q-39xc-vjpf)" },
      JSON.stringify({ pattern, options }));
  }
}
// Independent expected matches for the glob forms used by lint/build tooling.
const cases: [string, string, boolean, Options?][] = [
  ["**/*.ts", "src/lib/file.ts", true], ["**/*.ts", "src/lib/file.js", false],
  ["src/*.{ts,tsx}", "src/page.tsx", true], ["src/*.{ts,tsx}", "src/lib/a.ts", false],
  ["file?.[jt]s", "file1.ts", true], ["file?.[jt]s", "file10.ts", false],
  ["**/*", ".env", false], ["**/*", ".env", true, { dot: true }],
  ["*.ts", "A.TS", true, { nocase: true }], ["@(foo|bar).ts", "foo.ts", true],
  ["?(foo).ts", ".ts", true, { dot: true }], ["!(foo).ts", "bar.ts", true],
  ["!(foo).ts", "foo.ts", false], ["*.ts", "dir\\file.ts", false, { windows: true }],
  ["*.ts", "file.ts", true, { windows: true }], ["a\\*.ts", "a*.ts", true],
];
for (const [pattern, input, expected, options] of cases) {
  assert.equal(pm(pattern, options)(input), expected, pattern);
  assert.equal(pm.isMatch(input, pattern, options), expected, pattern);
  assert.equal(pm.makeRe(pattern, options).test(input), expected, pattern);
}
console.log("picomatch policy and ordinary globs verified");
