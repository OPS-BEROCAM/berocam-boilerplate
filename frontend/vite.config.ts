import path from "node:path"
import react from "@vitejs/plugin-react-swc"
import { TanStackRouterVite } from "@tanstack/router-vite-plugin"
import { defineConfig } from "vite"

export default defineConfig(({ mode }) => {
  const isProd = mode === "production"
  return {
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
      alias: [
        { find: "@", replacement: path.resolve(__dirname, "./src") },
        // Solo alias del paquete raíz; mantiene subrutas como lib/css/...
        { find: /^react-big-calendar$/, replacement: "react-big-calendar" },
        ...(isProd
          ? [
              { find: "@tanstack/react-query-devtools", replacement: path.resolve(__dirname, "./src/stubs/empty.ts") },
              { find: "@tanstack/router-devtools", replacement: path.resolve(__dirname, "./src/stubs/empty.ts") },
              { find: "@tanstack/query-devtools", replacement: path.resolve(__dirname, "./src/stubs/empty.ts") },
            ]
          : []),
      ],
    },
    plugins: [react(), TanStackRouterVite()],
    build: {
      sourcemap: false,
      minify: "esbuild",
      rollupOptions: {
        treeshake: false,
      },
    },
  }
})
