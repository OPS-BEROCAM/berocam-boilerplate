// src/routes/$dominio/qr-operador.tsx
import { createRoute } from "@tanstack/react-router"
import { DominioLayoutRoute } from "./_layout"
import { Box, Heading, Text } from "@chakra-ui/react"
import QRCode from "react-qr-code"

export const DominioQrOperadorRoute = createRoute({
  path: "/qr-operador",
  getParentRoute: () => DominioLayoutRoute,
  // Normalizamos el search para que `value` sea SIEMPRE un string
  validateSearch: (search: Record<string, unknown>) => ({
    value:
      typeof search.value === "string"
        ? search.value
        : search.value != null
        ? JSON.stringify(search.value)
        : "",
  }),
  component: QrOperadorPage,
})

function QrOperadorPage() {
  const { value } = DominioQrOperadorRoute.useSearch()
  const qrValue = value || ""

  if (!qrValue) {
    return (
      <Box p={6}>
        <Heading size="md" mb={2}>
          QR de acceso
        </Heading>
        <Text fontSize="sm" color="gray.600">
          Falta el parámetro <code>value</code> en la URL.
        </Text>
      </Box>
    )
  }

  return (
    <Box
      minH="100vh"
      bg="gray.50"
      display="flex"
      alignItems="center"
      justifyContent="center"
      px={4}
    >
      <Box
        bg="white"
        p={6}
        borderRadius="lg"
        boxShadow="md"
        textAlign="center"
        maxW="sm"
        w="full"
      >
        <Heading size="md" mb={4}>
          Muestra este QR a la cuenta/usuario
        </Heading>

        <Box
          bg="white"
          p={4}
          borderRadius="md"
          borderWidth="1px"
          display="inline-block"
        >
          {/* Aquí SIEMPRE le pasamos un string */}
          <QRCode value={qrValue} size={256} />
        </Box>

        <Text mt={4} fontSize="sm" color="gray.600" wordBreak="break-all">
          Código asociado: <code>{qrValue}</code>
        </Text>
      </Box>
    </Box>
  )
}

export default QrOperadorPage
