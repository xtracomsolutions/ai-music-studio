import type { NextConfig } from "next";

// Where the FastAPI backend is reachable from the Next.js server. Browser requests go to
// same-origin /api/* and are proxied, so the session cookie stays first-party.
const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  output: "standalone",
  poweredByHeader: false,
  experimental: {
    // /api/* rewrites buffer the request body up to this limit (default 10 MB). Uploads above
    // it were truncated and the backend hung waiting for the rest, so keep it above the
    // backend's MAX_UPLOAD_BYTES (100 MB by default). The backend still enforces the real limit.
    proxyClientMaxBodySize: "110mb",
    // Large uploads are probed and stored before the backend answers; allow 2 minutes.
    proxyTimeout: 120_000,
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), geolocation=(), microphone=(self)" },
        ],
      },
    ];
  },
};

export default nextConfig;
