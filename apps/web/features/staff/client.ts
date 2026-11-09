import { createFinSightClient, type components } from "@finsight/contracts";
import { AuthError, withCurrentIdentity, type Identity } from "../auth/session";

type Schemas = components["schemas"];
type StaffActor = Pick<Identity, "organization_id" | "user_id" | "authorization_version">;
export type StaffMember = Schemas["StaffMemberResponse"];
export type Assignment = Schemas["StaffAssignment"];
export type CreateStaff = Schemas["CreateStaffRequest"];
export type BranchEntry = Schemas["BranchDirectoryEntry"];

const api = createFinSightClient("", {
  cache: "no-store",
  credentials: "same-origin",
  redirect: "error",
});
const writeTimeout = 26_000;

export class StaffError extends Error {
  constructor(readonly status: number) {
    super("Staff request failed");
  }
}

function result<T>({ data, response }: { data?: T; response: Response }): NonNullable<T> {
  if (!response.ok) throw new StaffError(response.status);
  if (data === undefined || data === null) throw new StaffError(502);
  return data;
}

async function writeHeaders(csrf: () => Promise<string>) {
  return { Origin: window.location.origin, "X-CSRF-Token": await csrf() };
}

export function staffClient(expected: StaffActor) {
  async function inSession<T>(
    operation: (csrf: () => Promise<string>) => Promise<T>,
    signal?: AbortSignal,
  ): Promise<T> {
    try {
      return await withCurrentIdentity(async (current, getCsrf) => {
        signal?.throwIfAborted();
        if (!current || current.organization_id !== expected.organization_id ||
          current.user_id !== expected.user_id ||
          current.authorization_version !== expected.authorization_version ||
          !current.permissions.includes("users:manage")) {
          throw new StaffError(401);
        }
        return operation(async () => {
          const token = await getCsrf();
          if (!token.startsWith("fsc1.s.")) throw new StaffError(401);
          return token;
        });
      }, signal);
    } catch (error) {
      if (error instanceof StaffError || signal?.aborted) throw error;
      throw new StaffError(error instanceof AuthError ? error.status : 0);
    }
  }

  function deadline(signal?: AbortSignal) {
    const timeout = AbortSignal.timeout(4_000);
    return signal ? AbortSignal.any([signal, timeout]) : timeout;
  }

  return {
    list(after?: string, signal?: AbortSignal) {
      return inSession(async () => result(await api.GET("/api/v1/users", {
        params: { query: { ...(after === undefined ? {} : { after }), limit: 25 } },
        signal: deadline(signal),
      })), signal);
    },
    branches(after?: string, signal?: AbortSignal) {
      return inSession(async () => result(await api.GET("/api/v1/branches", {
        params: { query: { ...(after === undefined ? {} : { after }), limit: 50 } },
        signal: deadline(signal),
      })), signal);
    },
    create(payload: CreateStaff) {
      return inSession(async csrf => result(await api.POST("/api/v1/users", {
        params: { header: await writeHeaders(csrf) },
        body: payload,
        signal: AbortSignal.timeout(writeTimeout),
      })));
    },
    replace(userId: string, assignment: Assignment, version: string) {
      return inSession(async csrf => result(await api.PUT("/api/v1/users/{user_id}/access", {
        params: { path: { user_id: userId }, header: await writeHeaders(csrf) },
        body: { assignment, expected_authorization_version: version },
        signal: AbortSignal.timeout(writeTimeout),
      })));
    },
    deactivate(userId: string, version: string) {
      return inSession(async csrf => result(await api.POST("/api/v1/users/{user_id}/deactivate", {
        params: { path: { user_id: userId }, header: await writeHeaders(csrf) },
        body: { expected_authorization_version: version },
        signal: AbortSignal.timeout(writeTimeout),
      })));
    },
  };
}
