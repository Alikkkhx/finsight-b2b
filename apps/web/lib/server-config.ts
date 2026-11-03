// Pure validation shared by Next configuration and the server-only data adapter.
export function apiOrigin(value: string | undefined, profile = "host"): string {
  try {
    if (!["host", "compose"].includes(profile)) throw new Error();
    const url = new URL(value ?? "http://127.0.0.1:8000");
    const allowed = profile === "compose" ? url.origin === "http://api:8000"
      : ["127.0.0.1", "[::1]"].includes(url.hostname);
    if (url.protocol !== "http:" || !allowed
      || url.username || url.password || url.pathname !== "/" || url.search || url.hash) {
      throw new Error();
    }
    return url.origin;
  } catch {
    // Do not include the rejected value, which may contain credentials.
    throw new Error("Invalid FINSIGHT_API_URL: use the explicit local profile origin without credentials, path or query");
  }
}
