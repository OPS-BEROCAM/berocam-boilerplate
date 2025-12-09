// src/routes/$dominio/acceso/$asignacionId.tsx
import { createRoute, redirect } from "@tanstack/react-router"
import { DominioLayoutRoute } from "../_layout"
import { Box, Button, Heading, Text } from "@chakra-ui/react"
import { useState } from "react"
import { Scanner as QrScanner } from "@yudiel/react-qr-scanner"
import { AsignacionesService, type UserPublic } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { RouteTemplate, isRouteAllowedForRole, mapRawRole, getHomeRouteForRole, } from "@/security/rolePermissions"


export const DominioAccesoAsignacionRoute = createRoute({
  path: "/acceso/$asignacionId",
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
    const qc = context.queryClient
    const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
    const appRole = mapRawRole(currentUser?.role_name)

    // Si no hay rol o no tiene permiso → redirigimos a su home
    if (
      !appRole ||
      !isRouteAllowedForRole(appRole, RouteTemplate.ACCESOS_ASSIGNMENT_ID)
    ) {
      const homeTemplate = getHomeRouteForRole(appRole)
      throw redirect({
        to: homeTemplate,
        params: { dominio: params.dominio },
        replace: true,
      })
    }
  },
  component: AccesoAsignacionPage,
})

function AccesoAsignacionPage() {
  const { asignacionId } = DominioAccesoAsignacionRoute.useParams()
  const search = DominioAccesoAsignacionRoute.useSearch() as { expected?: string }
  const expected = search?.expected
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const [scanned, setScanned] = useState<string | null>(null)
  const [status, setStatus] = useState<"idle" | "checking" | "ok" | "error">("idle")
  const [reason, setReason] = useState<string | null>(null)

  const handleResult = async (value: string) => {
    if (!value || status === "checking" || status === "ok") return
    setScanned(value)
    setStatus("checking")
    setReason(null)

    try {
      const resp = await (AsignacionesService as any)
        .asignacionesVerificarQrAcceso(asignacionId, { scanned_value: value })

      if (resp.ok) {
        setStatus("ok")
        showSuccessToast("Acceso verificado correctamente.")
      } else {
        setStatus("error")
        setReason(resp.reason || "El QR no es válido para esta asignación.")
        showErrorToast(resp.reason || "QR no válido.")
      }
    } catch (e) {
      setStatus("error")
      setReason("Error al verificar el QR.")
      showErrorToast("Error al verificar el QR.")
    }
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
        maxW="sm"
        w="full"
        textAlign="center"
      >
        <Heading size="md" mb={2}>
          Verificación de acceso
        </Heading>

        {expected && (
          <Text fontSize="xs" color="gray.500" mb={2}>
            Esperado: <code>{expected}</code>
          </Text>
        )}

        <Text fontSize="sm" color="gray.600" mb={4}>
          Apunta la cámara al QR que te muestra el equipo.
        </Text>

        <Box borderRadius="md" overflow="hidden" mb={4}>
          <QrScanner
            constraints={{ facingMode: "environment" }}
            styles={{ container: { width: "100%" }}}
            onScan={(detectedCodes) => {
                const value = detectedCodes[0]?.rawValue
                if (value) handleResult(value)
            }}
            onError={(err) => {
              console.error(err)
            }}
          />
        </Box>

        {scanned && (
          <Text fontSize="xs" color="gray.600" mb={2}>
            Leído: <code>{scanned}</code>
          </Text>
        )}

        {status === "ok" && (
          <Text fontSize="sm" color="green.600" mb={2}>
            Código correcto. El acceso está verificado.
          </Text>
        )}

        {status === "error" && (
          <Text fontSize="sm" color="red.600" mb={2}>
            {reason || "QR no válido. Inténtalo de nuevo."}
          </Text>
        )}

        {status !== "checking" && (
          <Button
            mt={2}
            size="sm"
            onClick={() => {
              setScanned(null)
              setStatus("idle")
              setReason(null)
            }}
          >
            Reintentar escaneo
          </Button>
        )}
      </Box>
    </Box>
  )
}
