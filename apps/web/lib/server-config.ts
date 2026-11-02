// Pure validation shared by Next configuration and the server-only data adapter.
export function apiOrigin(value: string | undefined): string {
  try {
    const url = new URL(value ?? "http://127.0.0.1:8000");
    if (url.protocol !== "http:" || !["127.0.0.1", "[::1]"].includes(url.hostname)
      || url.username || url.password || url.pathname !== "/" || url.search || url.hash) {
      throw new Error();
    }
    return url.origin;
  } catch {
    // Do not include the rejected value, which may contain credentials.
    throw new Error("Invalid FINSIGHT_API_URL: use a loopback HTTP origin without credentials, path or query");
  }
}
