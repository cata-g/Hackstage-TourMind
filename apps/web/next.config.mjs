// The browser only talks to the web origin: /api/* is proxied to FastAPI, so the session cookie (httpOnly,
// SameSite=Lax, 01 §3) stays first-party and no CORS is needed. Routes under src/app/api (e.g. /api/health)
// win over the rewrite. Rewrites are fixed at build time: the Docker build sets API_INTERNAL_URL.
const apiUrl = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  // gzip would buffer the SSE stream of /api/events
  compress: false,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
};

export default nextConfig;
