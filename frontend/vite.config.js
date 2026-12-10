import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const certDir = path.resolve(__dirname, "certs");
// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host:'127.0.0.1',
    // Local HTTPS (Spotify OAuth needs it) only when the mkcert files exist; plain HTTP otherwise.
    https: fs.existsSync(path.join(certDir, "localhost.pem"))
      ? {
          cert: fs.readFileSync(path.join(certDir, "localhost.pem")),
          key: fs.readFileSync(path.join(certDir, "localhost-key.pem")),
        }
      : undefined,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:5000",
        changeOrigin: true,
        secure: false,
      },
    },
  },
});
