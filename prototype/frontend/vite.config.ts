import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Security headers. Dev needs inline scripts + a websocket for hot reload; the production policy does not.
const common = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "X-Frame-Options": "SAMEORIGIN",
  "Permissions-Policy": "camera=(), microphone=(self), geolocation=(), interest-cohort=()",
  "Cross-Origin-Opener-Policy": "same-origin",
};
const base = "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; font-src 'self'; object-src 'none'; worker-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'";
const devCsp = `${base}; script-src 'self' 'unsafe-inline'; connect-src 'self' ws://localhost:5173 ws://127.0.0.1:5173`;
const prodCsp = `${base}; script-src 'self'; connect-src 'self'; upgrade-insecure-requests`;

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8000" },
    headers: { ...common, "Content-Security-Policy": devCsp },
  },
  preview: {
    port: 4173,
    proxy: { "/api": "http://127.0.0.1:8000" },
    headers: { ...common, "Content-Security-Policy": prodCsp },
  },
});
