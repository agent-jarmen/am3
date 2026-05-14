import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

/**
 * Build directly into `desktop_shell/static` so FastAPI can keep serving a
 * plain static bundle while the source of truth moves into this workspace.
 */
export default defineConfig({
  base: "/static/",
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      /**
       * Local development keeps the same browser contract as production:
       * React calls `/api/*`, `desktop_shell` owns auth/backend routing, and
       * `am-server` remains the real product API behind the shell.
       */
      "/api": {
        target: "http://127.0.0.1:3030",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "../../desktop_shell/static",
    emptyOutDir: true,
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup-tests.ts",
  },
});
