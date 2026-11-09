import { createFinSightClient } from "@finsight/contracts";
import type { ApiError, components } from "@finsight/contracts";

async function checkConsumer() {
  const client = createFinSightClient("http://127.0.0.1:8000");
  const live = await client.GET("/health/live");
  if (live.data) {
    const status: "alive" = live.data.status;
    void status;
    // @ts-expect-error A successful liveness response has no error message.
    live.data.message;
  }
  const ready = await client.GET("/health/ready");
  if (ready.data) {
    const state: "up" = ready.data.checks.postgresql;
    const queue: "up" = ready.data.checks.redis;
    const storage: "up" = ready.data.checks.s3;
    void [state, queue, storage];
  }
  if (ready.error) {
    const error: ApiError = ready.error;
    const requestId: string = error.request_id;
    const details: string[] = error.details;
    void [requestId, details];
    // @ts-expect-error Errors have no health-check payload.
    error.checks;
  }
  const staff = await client.GET("/api/v1/users", { params: { query: { limit: 25 } } });
  const employee = staff.data?.items[0];
  if (employee) {
    const version: string = employee.authorization_version;
    const branches: string[] = employee.assignment.branch_ids;
    void [version, branches];
    // @ts-expect-error The directory does not return credentials.
    employee.password;
  }
  const directory = await client.GET("/api/v1/branches", { params: { query: { limit: 25 } } });
  if (directory.data) {
    const cursor: string | null = directory.data.next_cursor;
    const status: "active" | "inactive" | undefined = directory.data.items[0]?.status;
    void [cursor, status];
  }
  // @ts-expect-error The branch directory accepts GET only.
  await client.POST("/api/v1/branches");
  // @ts-expect-error The API does not accept POST on liveness.
  await client.POST("/health/live");
  // @ts-expect-error This operation does not accept a request body.
  await client.GET("/health/live", { body: { value: 1 } });
  // @ts-expect-error The API says request_id is a string, not a number.
  const wrongId: ApiError["request_id"] = 1;
  // @ts-expect-error The serialized response always includes its status.
  const missingStatus: components["schemas"]["LiveResponse"] = {};
  void [wrongId, missingStatus];
}

void checkConsumer; // Compilation only: no network request is executed by this file.
