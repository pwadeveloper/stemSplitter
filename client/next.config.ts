import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Proxy API calls to the FastAPI backend so the browser never makes a
  // cross-origin request (no CORS setup needed on the Python side).
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: "http://127.0.0.1:8000/:path*",
      },
    ];
  },
  experimental: {
    // Audio uploads (especially .wav) easily exceed the 10MB default.
    proxyClientMaxBodySize: "200mb",
  },
};

export default nextConfig;
