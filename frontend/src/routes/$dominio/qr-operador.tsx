import { createRoute } from "@tanstack/react-router"
import { DominioLayoutRoute } from "./_layout"
import { Box, Heading, Text } from "@chakra-ui/react"
import QRCode from "react-qr-code"

export const DominioQrOperadorRoute = createRoute({
  path: "/qr-operador",
  getParentRoute: () => DominioLayoutRoute,
  component: QrOperadorPage,
})

function QrOperadorPage() {
  const search = DominioQrOperadorRoute.useSearch() as { value?: string }
  const value = search?.value ?? ""

  if (!value) {
    return (
      <Box p={6}>
        <Heading size="md" mb={2}>QR de acceso</Heading>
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
          Muestra este QR al cliente
        </Heading>

        <Box
          bg="white"
          p={4}
          borderRadius="md"
          borderWidth="1px"
          display="inline-block"
        >
          <QRCode value={value} size={256} />
        </Box>

        <Text mt={4} fontSize="sm" color="gray.600">
          Código asociado: <code>{value}</code>
        </Text>
      </Box>
    </Box>
  )
}
