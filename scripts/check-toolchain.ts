import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "..");
const read = (file: string): string => readFileSync(resolve(root, file), "utf8");
const manifest = JSON.parse(read("package.json")) as {
  engines: { node: string; pnpm: string };
  packageManager: string;
};
const expectedNode = read(".node-version").trim();
const expectedPnpm = manifest.packageManager.split("@")[1];
const currentPnpm = process.env.npm_config_user_agent?.match(/^pnpm\/([^ ]+)/)?.[1];
const failures: string[] = [];

if (manifest.engines.node !== expectedNode || process.versions.node !== expectedNode) {
  failures.push(`Expected Node ${expectedNode}; running ${process.versions.node}. Check engines.node.`);
}
if (!expectedPnpm || manifest.engines.pnpm !== expectedPnpm || currentPnpm !== expectedPnpm) {
  failures.push(`Run via pnpm ${expectedPnpm}; detected ${currentPnpm ?? "no pnpm user agent"}.`);
}

console.log(JSON.stringify({ node: process.versions.node, pnpm: currentPnpm, failures }, null, 2));
process.exitCode = failures.length ? 1 : 0;
