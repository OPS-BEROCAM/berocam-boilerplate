import {
  MutationCache,
  QueryCache,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query"

import { RouterProvider, createRouter } from "@tanstack/react-router"
import  { StrictMode } from "react"
import ReactDOM from "react-dom/client"

import { routeTree } from "./customRouteTree"


import { ApiError, OpenAPI } from "./client"
import { EmpresaProvider } from "./components/ui/empresaprovider"
import { obtenerDominio } from "./utils"
// 👇 Añade este import
import "react-international-phone/style.css"


OpenAPI.BASE = `${import.meta.env.VITE_API_URL}/api/v1/${obtenerDominio()}`
console.log ("API Base URL:", OpenAPI.BASE)   

OpenAPI.TOKEN = async () => {
  return localStorage.getItem("access_token") || ""
}

const handleApiError = (error: Error) => {
  if (error instanceof ApiError && [401, 403].includes(error.status)) {
    localStorage.removeItem("access_token")
    window.location.href = "/login"
  }
}
const queryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: handleApiError,
  }),
  mutationCache: new MutationCache({
    onError: handleApiError,
  }),
})

const router = createRouter({ routeTree })
declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router
  }
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <EmpresaProvider>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </EmpresaProvider>
  </StrictMode>,
)
