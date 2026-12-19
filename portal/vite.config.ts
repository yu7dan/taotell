import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// A static single-page app. All data comes from /data/*.json, published next
// to the site by scripts/portal-publish.sh; nothing is fetched from elsewhere.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "dist", sourcemap: false, target: "es2022" },
  server: { host: "127.0.0.1", port: 5180 },
});
