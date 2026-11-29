import { defineConfig } from "@playwright/test";
import path from "node:path";

export default defineConfig({
  testDir: "../tests",
  testMatch: "prediction-model-settings.spec.ts",
  outputDir: "../test-results/prediction-model-settings",
  workers: 1,
  timeout: 60000,
  use: {
    baseURL: "http://127.0.0.1:5197",
    browserName: "chromium",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 900 } } },
    { name: "mobile", use: { viewport: { width: 320, height: 800 } } },
  ],
  webServer: {
    command: `${process.platform === "win32" ? "pnpm.cmd" : "pnpm"} dev --host 127.0.0.1 --port 5197 --strictPort`,
    cwd: path.resolve(import.meta.dirname, ".."),
    env: {
      VITE_API_URL: "http://127.0.0.1:5197",
      VITE_SOCKET_URL: "http://127.0.0.1:5197",
    },
    url: "http://127.0.0.1:5197",
    reuseExistingServer: false,
  },
});
