import { Outlet, createRootRoute } from "@tanstack/react-router"
import React, { Suspense } from "react"

import NotFound from "@/components/Common/NotFound"

// ⚠️ Solo definimos la carga perezosa en DEV
const Devtools = 
  import.meta.env.DEV
  ? React.lazy(async () => {
      const [{ TanStackRouterDevtools }, { ReactQueryDevtools }] = await Promise.all([
        import("@tanstack/router-devtools"),
        import("@tanstack/react-query-devtools"),
      ])
      return {
      default: () => (
        <>
          <TanStackRouterDevtools />
          <ReactQueryDevtools initialIsOpen={false}/>
        </>
      ),
    }
  })
  : () => null // en PROD no renderiza nada y NO hay imports

export const rootRoute = createRootRoute({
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
