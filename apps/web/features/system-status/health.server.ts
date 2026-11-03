import "server-only";
import { apiOrigin } from "../../lib/server-config.ts";
import { readHealth } from "./read-health.ts";

export function systemHealth() {
  return readHealth(apiOrigin(process.env.FINSIGHT_API_URL, process.env.FINSIGHT_RUNTIME_PROFILE));
}
