import { defineConfig, devices } from "@playwright/test";

const PORT = Number(process.env.E2E_PORT ?? 4491);
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: 4,
  reporter: process.env.CI ? "github" : "line",
  use: { baseURL: `http://127.0.0.1:${PORT}`, trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } } },
    { name: "phone", use: { ...devices["Pixel 7"] }, grep: /@every-size/ },
  ],
  webServer: {
    command: `uv run librarycard --no-browser --port ${PORT}`,
    cwd: "..",
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: false,
    env: { LIBRARYCARD_DATA_DIR: `test-results/data-${process.pid}`, LIBRARYCARD_LMSTUDIO_URL: "http://127.0.0.1:9/v1", LIBRARYCARD_OLLAMA_URL: "http://127.0.0.1:9/v1" },
  },
});
