// src/routes/$dominio/_layout.tsx

import { Flex } from "@chakra-ui/react"
import { Outlet, createRoute, redirect,useNavigate  } from "@tanstack/react-router"
import { useEffect } from "react"

import Navbar from "@/components/Common/Navbar"
import Sidebar from "@/components/Common/Sidebar"
import { isLoggedIn } from "@/hooks/useAuth"
import useAuth from "@/hooks/useAuth"
import { rootRoute } from "../__root" // 👈 O usa tu layout superior si lo tienes
 

export const DominioLayoutRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/$dominio", // 👈 mismo segmento que antes
  beforeLoad: ({ params }) => {
    console.log("🚀 Entró en el beforeLoad del layout de dominio ", params.dominio)
    if (!isLoggedIn()) {
      
      throw redirect({
        to: "/$dominio/login", params: { dominio: params.dominio }, replace: true,
      })
    } else {
      console.log("🚀 Entró en el layout de dominio")
    }
  },
  component: Layout,
})

function Layout() {

  const { dominio } = DominioLayoutRoute.useParams()

  const navigate = useNavigate()
  const { user } = useAuth()

  useEffect(() =>{
  console.log("🚀 Entró en el useEffect por cambios")

  if (!user) return

  const dominioUsuario =  user.dominio
  const isLogin = location.pathname.includes("/login")
  const locationContieneDominio = location.pathname.startsWith(`/${dominio}`)

  console.log("dominio_usuario", dominioUsuario)
  console.log("dominio_actual", dominio)
  console.log("pathname", location.pathname)

  if (!isLogin && (!locationContieneDominio || dominio !== dominioUsuario)) {
    const nuevaRuta = location.pathname.replace(`/${dominio}`, `/${dominioUsuario}`)
    console.warn(`Dominio inválido. Redirigiendo de ${dominio} a ${nuevaRuta}`)
    navigate({ to: nuevaRuta, params:{dominio}, replace: true })  // ← redirección silenciosa
  }
}, [dominio, user, location.pathname])

  useEffect(() => {
    console.log("✅ Entró en el layout")
  }, [])

  console.log("✅ Layout de dominio cargado")
  return (
    <Flex direction="column" h="100vh">
      <Navbar />
      <Flex flex="1" overflow="auto">
        <Flex overflow={"hidden"} minH="0">
          <Sidebar />
        </Flex>
        <Flex flex="1" direction="column" p={4} minH="0" overflowY="auto">
          <Outlet />
        </Flex>
      </Flex>
    </Flex>
  )
}

export default Layout