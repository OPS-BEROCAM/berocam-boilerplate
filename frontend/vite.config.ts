  import path from "node:path"
import { TanStackRouterVite } from "@tanstack/router-vite-plugin"
import react from "@vitejs/plugin-react-swc"
import { defineConfig } from "vite"

// https://vitejs.dev/config/
export default defineConfig({
  base: "/", 
   server: {
    allowedHosts: [
      '3a4173c82f53.ngrok-free.app','methodology-passed-capabilities-remarkable.trycloudflare.com' // tu dominio de ngrok
    ],
    headers: {
      "ngrok-skip-browser-warning": "false", // Evita el mensaje de advertencia de ngrok
    }
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  plugins: [react(), TanStackRouterVite()],
})
