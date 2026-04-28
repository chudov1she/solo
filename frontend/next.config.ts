import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Allow dev assets/HMR when accessing app via public domain through reverse proxy.
  allowedDevOrigins: ["nspd.mooo.com"],
};

export default nextConfig;
