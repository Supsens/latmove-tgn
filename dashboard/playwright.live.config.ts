import { defineConfig, devices } from "@playwright/test";
import { resolve } from "node:path";

const python = resolve("..", ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const fixtureServer = resolve("..", "tests", "phase2", "live_server.py");

export default defineConfig({
  testDir: "./e2e",
  testMatch: "live.spec.ts",
  workers: 1,
  reporter: "line",
  use: { baseURL: "http://127.0.0.1:3104", trace: "retain-on-failure" },
  webServer: [
    {
      command: "npm run start -- --port 3104",
      url: "http://127.0.0.1:3104/live",
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `"${python}" "${fixtureServer}"`,
      url: "http://127.0.0.1:18114/docs",
      env: { LATMOVE_CORS_ORIGINS: "http://127.0.0.1:3104" },
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
  projects: [{ name: "chrome", use: { ...devices["Desktop Chrome"], channel: "chrome" } }],
});
