const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";

export default {
  // Same-origin proxy so the HttpOnly session cookie just works.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
  experimental: { proxyTimeout: 120000 },
};
