import type { NextConfig } from "next";

const API = process.env.AUTOCLIP_API_URL ?? "http://127.0.0.1:8787";

const nextConfig: NextConfig = {
  async rewrites() {
    // All browser traffic goes through /api/* so there is no CORS and no
    // hardcoded backend port in client code.
    return [{ source: "/api/:path*", destination: `${API}/:path*` }];
  },
};

export default nextConfig;
