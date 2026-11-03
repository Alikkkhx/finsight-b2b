import type { NextConfig } from "next";
import { resolve } from "node:path";
import { apiOrigin } from "./lib/server-config.ts";

apiOrigin(process.env.FINSIGHT_API_URL, process.env.FINSIGHT_RUNTIME_PROFILE);
process.env.NEXT_TELEMETRY_DISABLED = "1";

const config: NextConfig = {
  output: "standalone",
  outputFileTracingRoot: resolve(process.cwd(), "../.."),
  poweredByHeader: false,
  reactStrictMode: true,
  async headers() {
    return [{ source: "/:path*", headers: [
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "Referrer-Policy", value: "no-referrer" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
    ] }];
  },
};
export default config;
