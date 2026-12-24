import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => {
  // One .env at the project root serves both the API and the website.
  const env = loadEnv(mode, "..", "");
  return {
    envDir: "..",
    plugins: [react(), tailwindcss()],
    server: {
      port: 5173,
      strictPort: true,
      proxy: env.API_PROXY_TARGET ? { "/api": env.API_PROXY_TARGET } : undefined,
    },
    test: {
      environment: "jsdom",
      setupFiles: "./src/test/setup.ts",
      env: { VITE_API_BASE_URL: "/api" },
    },
  };
});
