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
    https: {
      cert: fs.readFileSync(path.join(certDir, "localhost.pem")),
      key: fs.readFileSync(path.join(certDir, "localhost-key.pem")),
    },
    proxy: {
      "/api": {
        target: "http://127.0.0.1:5000",
        changeOrigin: true,
        secure: false,
      },
    },
  },
});
