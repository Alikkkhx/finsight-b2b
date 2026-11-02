import createClient from "openapi-fetch";
import type { ClientOptions } from "openapi-fetch";
import type { components, paths } from "./generated/schema.js";

export type { components, operations, paths } from "./generated/schema.js";
export type ApiError = components["schemas"]["ErrorResponse"];

// The API origin is supplied by the consumer; paths already include any API prefix.
export function createFinSightClient(baseUrl: string, options: Omit<ClientOptions, "baseUrl"> = {}) {
  return createClient<paths>({ ...options, baseUrl });
}

export type FinSightClient = ReturnType<typeof createFinSightClient>;
