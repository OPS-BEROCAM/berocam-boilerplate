// src/routes/$dominio/acciones/resultado.tsx
import { createRoute } from "@tanstack/react-router"
import { DominioLayoutRoute } from "../_layout"
import { Container, Heading, Text, Box, VStack } from "@chakra-ui/react"

export const DominioAccionesResultadoRoute = createRoute({
  path: "/acciones/resultado",
  getParentRoute: () => DominioLayoutRoute,
  component: ResultadoAccionPage,
})

function ResultadoAccionPage() {
  // Lee los query params ?accion=...&orden=...
  const { accion = "", orden = "" } =
    DominioAccionesResultadoRoute.useSearch() as { accion?: string; orden?: string }

  const a = (accion || "").toLowerCase()
  const map: Record<string, { title: string; body: string }> = {
    confirmada: { title: "¡Orden confirmada!", body: "Hemos registrado tu confirmación. ¡Gracias!" },
    cancelada:  { title: "Orden cancelada",   body: "Hemos registrado la cancelación de tu orden." },
  }
  const msg = map[a] ?? { title: "Acción registrada", body: "Hemos recibido tu respuesta." }

  return (
    <Container maxW="lg" py={10}>
      <Box borderWidth="1px" borderRadius="lg" bg="white" p={6} boxShadow="sm">
        <VStack align="start" gap={3}>
          <Heading size="lg">{msg.title}</Heading>
          <Text>{msg.body}</Text>
          {orden}
        </VStack>
      </Box>
    </Container>
  )
}

export default DominioAccionesResultadoRoute
