import { defineConfig } from "@playwright/test";
import { resolve } from "node:path";

import live from "./playwright.live.config";

export default defineConfig({
  ...live,
  testMatch: ["live.spec.ts", "cloud-lab.spec.ts"],
  webServer: [
    ...(Array.isArray(live.webServer) ? live.webServer : []),
    {
      command: `"${resolve("..", ".venv/bin/python")}" "${resolve("..", "tests/phase2/lab_view_server.py")}"`,
      url: "http://127.0.0.1:18115/docs",
      env: { LATMOVE_CORS_ORIGINS: "http://127.0.0.1:3104" },
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
