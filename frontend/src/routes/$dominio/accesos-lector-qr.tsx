import { OpenAPI, type UserPublic } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import {
  RouteTemplate,
  getHomeRouteForRole,
  isRouteAllowedForRole,
  mapRawRole,
} from "@/security/rolePermissions"
import { Box, Button, Heading, Text, VStack } from "@chakra-ui/react"
import { createRoute, redirect } from "@tanstack/react-router"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Scanner as QrScanner } from "@yudiel/react-qr-scanner"
import { DominioLayoutRoute } from "./_layout"

type AccesoQrValidationPayload = {
  empresa_id: string
  acceso_id: string
}

type AccesoQrValidationResponse = {
  ok: boolean
  estado?: string
  nombre?: string
  edificio?: string
}

type ScannedAccessDetails = {
  nombreCompleto: string
  email?: string | null
  telefono?: string | null
  numeroDocumento?: string | null
  matriculaVehiculo?: string | null
  numAcompanantes?: number | null
  fechaHoraEntrada?: string | null
  fechaHoraSalida?: string | null
  margenEntrada?: number | null
  margenSalida?: number | null
}

export const DominioAccesosLectorQrRoute = createRoute({
  path: "/accesos/lector-qr",
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
    const qc = context.queryClient
    const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
    const role = mapRawRole(currentUser?.role_name)

    if (!isRouteAllowedForRole(role, RouteTemplate.ACCESOS)) {
      const to = getHomeRouteForRole(role)
      throw redirect({
        to,
        params: { dominio: params.dominio },
        replace: true,
      })
    }
  },
  component: AccesosLectorQrPage,
})

async function validarQrAcceso(
  payload: AccesoQrValidationPayload,
): Promise<AccesoQrValidationResponse> {
  const url = `${String(OpenAPI.BASE).replace(/\/$/, "")}/accesos/validar-qr`
  const token =
    typeof OpenAPI.TOKEN === "function"
      ? await OpenAPI.TOKEN({ method: "POST", url })
      : (OpenAPI as { TOKEN?: string }).TOKEN

  const headers = new Headers({
    Accept: "application/json",
    "Content-Type": "application/json",
  })

  if (token) {
    headers.set("Authorization", `Bearer ${token}`)
  }

  const credentials = OpenAPI.WITH_CREDENTIALS ? "include" : "same-origin"
  const response = await fetch(url, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
    credentials,
  })

  const raw = await response.text().catch(() => "")
  let data: Record<string, unknown> = {}

  if (raw) {
    try {
      data = JSON.parse(raw) as Record<string, unknown>
    } catch {
      data = { detail: raw }
    }
  }

  if (!response.ok) {
    const detail =
      typeof data.detail === "string"
        ? data.detail
        : raw || `HTTP ${response.status}`
    throw new Error(detail)
  }

  return data as unknown as AccesoQrValidationResponse
}

function AccesosLectorQrPage() {
  const { t } = useTranslation("$dominio")
  const { showErrorToast, showSuccessToast } = useCustomToast()

  const [status, setStatus] = useState<"idle" | "checking" | "ok" | "error">(
    "idle",
  )
  const [reason, setReason] = useState<string | null>(null)
  const [result, setResult] = useState<AccesoQrValidationResponse | null>(null)
  const [details, setDetails] = useState<ScannedAccessDetails | null>(null)

  const handleResult = async (value: string) => {
    if (!value || status === "checking" || status === "ok") return

    setStatus("checking")
    setReason(null)
    setResult(null)
    setDetails(null)

    let payload: AccesoQrValidationPayload

    try {
      const parsed = JSON.parse(value) as Record<string, unknown>
      const empresaId =
        typeof parsed.empresa_id === "string" ? parsed.empresa_id : ""
      const accesoId =
        typeof parsed.acceso_id === "string" ? parsed.acceso_id : ""

      if (!empresaId || !accesoId) {
        throw new Error(t("accesos.scanner.invalidQr"))
      }

      payload = {
        empresa_id: empresaId,
        acceso_id: accesoId,
      }

      setDetails({
        nombreCompleto:
          typeof parsed.nombre_completo === "string" ? parsed.nombre_completo : "",
        email: typeof parsed.email === "string" ? parsed.email : null,
        telefono: typeof parsed.telefono === "string" ? parsed.telefono : null,
        numeroDocumento:
          typeof parsed.numero_documento === "string"
            ? parsed.numero_documento
            : null,
        matriculaVehiculo:
          typeof parsed.matricula_vehiculo === "string"
            ? parsed.matricula_vehiculo
            : null,
        numAcompanantes:
          typeof parsed.num_acompanantes === "number"
            ? parsed.num_acompanantes
            : null,
        fechaHoraEntrada:
          typeof parsed.fecha_hora_entrada === "string"
            ? parsed.fecha_hora_entrada
            : null,
        fechaHoraSalida:
          typeof parsed.fecha_hora_salida === "string"
            ? parsed.fecha_hora_salida
            : null,
        margenEntrada:
          typeof parsed.margen_entrada === "number" ? parsed.margen_entrada : null,
        margenSalida:
          typeof parsed.margen_salida === "number" ? parsed.margen_salida : null,
      })
    } catch {
      const message = t("accesos.scanner.invalidQr")
      setStatus("error")
      setReason(message)
      showErrorToast(message)
      return
    }

    try {
      const response = await validarQrAcceso(payload)
      setResult(response)
      setStatus("ok")
      showSuccessToast(t("accesos.scanner.success"))
    } catch (error) {
      const message =
        error instanceof Error && error.message
          ? error.message
          : t("accesos.scanner.validationError")

      setStatus("error")
      setReason(message)
      showErrorToast(message)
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
          {t("accesos.scanner.title")}
        </Heading>

        <Text fontSize="sm" color="gray.600" mb={4}>
          {t("accesos.scanner.description")}
        </Text>

        <Box borderRadius="md" overflow="hidden" mb={4}>
          <QrScanner
            constraints={{ facingMode: "environment" }}
            styles={{ container: { width: "100%" } }}
            onScan={(detectedCodes) => {
              const value = detectedCodes[0]?.rawValue
              if (value) handleResult(value)
            }}
            onError={(error) => {
              console.error(error)
            }}
          />
        </Box>

        {status === "ok" && result && (
          <VStack gap={1} mb={2}>
            <Text fontSize="sm" color="green.600">
              {t("accesos.scanner.validated")}
            </Text>
            {(result.nombre || details?.nombreCompleto) ? (
              <Text fontSize="sm" color="gray.700">
                {t("accesos.scanner.name")}{" "}
                <strong>{result.nombre || details?.nombreCompleto}</strong>
              </Text>
            ) : null}
            {result.edificio ? (
              <Text fontSize="sm" color="gray.700">
                {t("accesos.scanner.building")}{" "}
                <strong>{result.edificio}</strong>
              </Text>
            ) : null}
            {details?.telefono ? (
              <Text fontSize="sm" color="gray.700">
                {t("accesos.scanner.phone")} <strong>{details.telefono}</strong>
              </Text>
            ) : null}
            {details?.email ? (
              <Text fontSize="sm" color="gray.700">
                {t("accesos.scanner.email")} <strong>{details.email}</strong>
              </Text>
            ) : null}
            {details?.numeroDocumento ? (
              <Text fontSize="sm" color="gray.700">
                {t("accesos.scanner.document")}{" "}
                <strong>{details.numeroDocumento}</strong>
              </Text>
            ) : null}
            {details?.matriculaVehiculo ? (
              <Text fontSize="sm" color="gray.700">
                {t("accesos.scanner.plate")}{" "}
                <strong>{details.matriculaVehiculo}</strong>
              </Text>
            ) : null}
            {typeof details?.numAcompanantes === "number" ? (
              <Text fontSize="sm" color="gray.700">
                {t("accesos.scanner.companions")}{" "}
                <strong>{details.numAcompanantes}</strong>
              </Text>
            ) : null}
            {details?.fechaHoraEntrada ? (
              <Text fontSize="sm" color="gray.700">
                {t("accesos.scanner.entry")}{" "}
                <strong>{new Date(details.fechaHoraEntrada).toLocaleString()}</strong>
              </Text>
            ) : null}
            {details?.fechaHoraSalida ? (
              <Text fontSize="sm" color="gray.700">
                {t("accesos.scanner.exit")}{" "}
                <strong>{new Date(details.fechaHoraSalida).toLocaleString()}</strong>
              </Text>
            ) : null}
            {typeof details?.margenEntrada === "number" ? (
              <Text fontSize="sm" color="gray.700">
                {t("accesos.scanner.entryMargin")}{" "}
                <strong>{details.margenEntrada}</strong>
              </Text>
            ) : null}
            {typeof details?.margenSalida === "number" ? (
              <Text fontSize="sm" color="gray.700">
                {t("accesos.scanner.exitMargin")}{" "}
                <strong>{details.margenSalida}</strong>
              </Text>
            ) : null}
          </VStack>
        )}

        {status === "error" && (
          <Text fontSize="sm" color="red.600" mb={2}>
            {reason || t("accesos.scanner.validationError")}
          </Text>
        )}

        {status !== "checking" && (
          <Button
            mt={2}
            size="sm"
            onClick={() => {
              setStatus("idle")
              setReason(null)
              setResult(null)
              setDetails(null)
            }}
          >
            {t("accesos.scanner.retry")}
          </Button>
        )}
      </Box>
    </Box>
  )
}

export default AccesosLectorQrPage
