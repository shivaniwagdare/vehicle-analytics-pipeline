import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// /api/* is proxied to the Flask API so the browser never hits CORS problems.
// API_URL is set by docker-compose (http://api:5000); defaults to localhost for non-Docker runs.
const API = process.env.API_URL || "http://localhost:5000";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": API } },
});
