import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In development the UI calls /api/... and Vite forwards it to the FastAPI server.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.API_URL ?? "http://localhost:8000",
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
