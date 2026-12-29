import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const api = "127.0.0.1:8000"; // `atcs serve` during frontend development

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    proxy: { "/api": `http://${api}`, "/ws": { target: `ws://${api}`, ws: true } },
  },
});
