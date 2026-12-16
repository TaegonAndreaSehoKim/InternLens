import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";
import process from "node:process";

const python = process.platform === "win32" ? "..\\.venv\\Scripts\\python.exe" : "../.venv/bin/python";
const baseURL = "http://127.0.0.1:5178";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  use: {
    baseURL,
    channel: process.env.PLAYWRIGHT_CHANNEL || undefined,
    screenshot: "only-on-failure",
    trace: "retain-on-failure"
  },
  webServer: [
    {
      command: `${existsSync(python) ? python : "python"} ../scripts/run_demo.py`,
      url: baseURL,
      gracefulShutdown: { signal: "SIGTERM", timeout: 6000 }
    },
    {
      command: "node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5179 --strictPort",
      url: "http://127.0.0.1:5179",
      env: {
        VITE_AUTH_MODE: "cognito",
        VITE_COGNITO_USER_POOL_ID: "us-east-2_example",
        VITE_COGNITO_APP_CLIENT_ID: "example"
      }
    }
  ]
});
