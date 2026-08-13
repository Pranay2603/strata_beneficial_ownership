import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // In development the API runs as a separate process on 8000. Proxying keeps
    // requests same-origin, so the frontend uses identical relative URLs here
    // and in production, where FastAPI serves this build itself.
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    // Cytoscape is large and only needed on views that draw a graph.
    chunkSizeWarningLimit: 900,
  },
});
