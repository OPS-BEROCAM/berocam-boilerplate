import { Box, Container, Text } from "@chakra-ui/react"
import { createRoute } from "@tanstack/react-router"
import Chatbot from "@/components/chat/Chatbot"
import useAuth from "@/hooks/useAuth"
import { DominioLayoutRoute } from "./_layout"




function Dashboard() {
  const { user: currentUser } = useAuth()
  console.log("🚀 Entró en el Dashboard de dominio", currentUser)
  return (
    <Container maxW="full" h="full" overflow="hidden">
      <Box pt={4} m={2}>
        <Text fontSize="2xl" maxW="sm">
          Hola, {currentUser?.full_name || currentUser?.email} 👋🏼
        </Text>
        <Text mb={4}>Bienvenido de nuevo!</Text>
        <Chatbot />
      </Box>
    </Container>
  )
}

export const DominioIndexRoute = createRoute({
  path: "/",
  component: Dashboard,
  getParentRoute: () => DominioLayoutRoute,
})
 

