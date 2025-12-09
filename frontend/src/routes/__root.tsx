// src/routes/__root.tsx (ajusta la ruta real de este archivo)
import {
  Outlet,
  createRootRouteWithContext,
} from "@tanstack/react-router"
import type { QueryClient } from "@tanstack/react-query"
import React, { Suspense } from "react"

import NotFound from "@/components/Common/NotFound"

// =========================
// Contexto tipado del router
// =========================
export interface RouterContext {
  queryClient: QueryClient
}

// ⚠️ Solo definimos la carga perezosa en DEV
const Devtools =
  import.meta.env.DEV
    ? React.lazy(async () => {
        const [{ TanStackRouterDevtools }, { ReactQueryDevtools }] =
          await Promise.all([
            import("@tanstack/router-devtools"),
            import("@tanstack/react-query-devtools"),
          ])

        return {
          default: () => (
            <>
              <TanStackRouterDevtools />
              <ReactQueryDevtools initialIsOpen={false} />
            </>
          ),
        }
      })
    : () => null // en PROD no renderiza nada y NO hay imports

export const rootRoute = createRootRouteWithContext<RouterContext>()({
  component: () => (
    <>
      <Outlet />
      <Suspense fallback={null}>
        <Devtools />
      </Suspense>
    </>
  ),
  notFoundComponent: () => <NotFound />,
})
