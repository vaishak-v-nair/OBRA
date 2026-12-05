import type { NextConfig } from "next";
import path from "node:path";
const config: NextConfig = { poweredByHeader: false, devIndicators: false, output: "standalone", outputFileTracingRoot: path.resolve(import.meta.dirname, "../..") };
export default config;
