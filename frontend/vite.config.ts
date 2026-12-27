import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const backend = "http://localhost:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // In development the browser talks to Vite, which forwards API calls to FastAPI.
    proxy: { "/api": backend, "/health": backend, "/ready": backend },
  },
  test: { environment: "jsdom", setupFiles: "./src/test/setup.ts" },
});
