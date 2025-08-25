// src/routes/$dominio/planning/availability.tsx
import { useMemo, useEffect } from "react"
import {
  Box,
  Button,
  Container,
  Flex,
  Grid,
  GridItem,
  Heading,
  HStack,
  NativeSelect,
  Spinner,
  Stat,
  Text,
  useBreakpointValue,
  Tag,
} from "@chakra-ui/react"
import { createRoute, useNavigate } from "@tanstack/react-router"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { DominioLayoutRoute } from "../_layout"
import type { UserPublic } from "@/client"
import { ServiciosService, ZonasGeograficasService, OpenAPI, OrdenServicioService } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { Field } from "@/components/ui/field"
import { useForm, FormProvider } from "react-hook-form"
import { useDominio } from "@/hooks/useDominio"
import moment from "moment"
import "moment/locale/es"

// -----------------------------------------------------------------------------
// Tipos de formulario (UI)
// -----------------------------------------------------------------------------

type FiltroValues = {
  zona_id: string
  tipo_servicio_id: string
  fecha: string // YYYY-MM-DD
}

moment.locale("es")

export const DominioPlanningAvailabilityRoute = createRoute({
  path: "/planning/availability",
  getParentRoute: () => DominioLayoutRoute,
  component: PantallaDisponibilidad,
  // ⬇️ Precarga desde la URL
  validateSearch: (search: Record<string, unknown>) => ({
    zonaId: (search.zonaId as string) ?? "",
    servicioId: (search.servicioId as string) ?? "",
    fecha: (search.fecha as string) ?? "",
    orderId: (search.orderId as string) ?? "",
    // soportamos parámetros nuevos opcionales
    preferHora: (search.preferHora as string) ?? "",
    ignoreAsignacionId: (search.ignoreAsignacionId as string) ?? "",
  }),
})

function PantallaDisponibilidad() {
  const dominio = useDominio()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const _currentUser = qc.getQueryData<UserPublic>(["currentUser"]) // por si se necesita empresa
  const { showErrorToast } = useCustomToast()
  const search = DominioPlanningAvailabilityRoute.useSearch() as {
    zonaId?: string
    servicioId?: string
    fecha?: string
    orderId?: string
    preferHora?: string
    ignoreAsignacionId?: string
  }

  const methods = useForm<FiltroValues>({
    mode: "onBlur",
    defaultValues: {
      zona_id: "",
      tipo_servicio_id: "",
      fecha: new Date().toISOString().slice(0, 10),
    },
  })
  const { watch, setValue } = methods
  const zonaId = watch("zona_id")
  const tipoServicioId = watch("tipo_servicio_id")
  const fecha = watch("fecha")

  // Sincroniza filtros con los search params al entrar / si cambian
  useEffect(() => {
    if (search.zonaId) setValue("zona_id", search.zonaId)
    if (search.servicioId) setValue("tipo_servicio_id", search.servicioId)
    if (search.fecha) setValue("fecha", search.fecha)
  }, [search.zonaId, search.servicioId, search.fecha, setValue])

  // Catálogos
  const { data: zonas, isLoading: loadingZonas } = useQuery({
    queryKey: ["zonas"],
    queryFn: () => ZonasGeograficasService.zonasGeograficasListarZonas(),
    staleTime: 5 * 60_000,
  })
  const { data: servicios, isLoading: loadingServicios } = useQuery({
    queryKey: ["servicios"],
    queryFn: () => ServiciosService.serviciosListarServicios(),
    staleTime: 5 * 60_000,
  })

  const zonaOptions = useMemo(
    () => [{ id: "", descripcion: "Selecciona una zona" }, ...(zonas ?? []).map((z: any) => ({ id: String(z.id), descripcion: z.nombre }))],
    [zonas]
  )
  const servicioOptions = useMemo(
    () => [{ id: "", descripcion: "Selecciona un servicio" }, ...(servicios ?? []).map((s: any) => ({ id: String(s.id), descripcion: s.nombre }))],
    [servicios]
  )

  // Opciones de fecha (–15 a +45 días alrededor de la seleccionada)
  const fechaOptions = useMemo(() => {
    const center = moment(fecha || new Date().toISOString().slice(0, 10))
    const start = center.clone().subtract(15, "days")
    const end = center.clone().add(45, "days")
    const arr: { id: string; descripcion: string }[] = []
    const d = start.clone()
    while (d.isSameOrBefore(end)) {
      arr.push({
        id: d.format("YYYY-MM-DD"),
        descripcion: d.format("ddd D MMM YYYY"),
      })
      d.add(1, "day")
    }
    return arr
  }, [fecha])

  // Orden asociada (si viene orderId en la URL)
  const { data: orden, isLoading: loadingOrden } = useQuery({
    queryKey: ["orden", search.orderId],
    enabled: Boolean(search.orderId),
    queryFn: () => OrdenServicioService.ordenServicioObtenerOrdenServicio(String(search.orderId)),
    staleTime: 60_000,
  })

  // Leyenda acerca de cómo se calcula la duración
  const calculoHint = useMemo(() => {
    if (search.orderId && !tipoServicioId) return "Usando duración de la orden (servicio más largo + buffer)"
    if (search.orderId && tipoServicioId) return "Usando orden + tipo de servicio; se prioriza la orden al calcular"
    if (!search.orderId && tipoServicioId) return "Usando duración del tipo de servicio"
    return ""
  }, [search.orderId, tipoServicioId])

  // Normaliza la respuesta nueva (slots) a un formato común para UI
  const normalizeResponse = (data: any) => {
    if (!data) return []
    const toHHmm = (t: any) => {
      if (typeof t === "string") return t.slice(0, 5)
      try { return String(t).slice(0, 5) } catch { return "--:--" }
    }
    if (Array.isArray(data.slots)) {
      return data.slots
        .filter((s: any) => s.capacidad_cumplida)
        .map((s: any) => ({
          hora_inicio: toHHmm(s.hora_inicio),
          hora_fin: toHHmm(s.hora_fin),
          estado: s.motivos && s.motivos.length ? "advertencia" : "valido",
        }))
    }
    // compat (por si quedase algún servicio antiguo)
    if (Array.isArray(data.disponibilidad)) {
      return data.disponibilidad.map((b: any) => ({
        hora_inicio: b.hora_inicio,
        hora_fin: b.hora_fin,
        estado: b.estado ?? "valido",
      }))
    }
    return []
  }

  // Disponibilidad: ahora basta zona + fecha + (tipo_servicio_id o orderId)
  const enabled = Boolean(zonaId && fecha && (tipoServicioId || search.orderId))

  const { data, isLoading, isFetching, error, refetch } = useQuery({
    queryKey: [
      "disponibilidad",
      zonaId,
      tipoServicioId,
      fecha,
      search.orderId || undefined,
      search.preferHora || undefined,
      search.ignoreAsignacionId || undefined,
    ],
    enabled,
    queryFn: async () => {
      // ✅ Forzamos fetch manual para evitar serialización errónea tipo zona_id[fecha]
      const base: string = (OpenAPI as any)?.BASE || ""
      const endpoint = `${base?.replace(/\/$/, "")}/disponibilidad/`

      const params = new URLSearchParams()
      params.set("zona_id", zonaId)
      params.set("fecha", fecha)
      if (tipoServicioId) params.set("tipo_servicio_id", tipoServicioId)
      if (search.orderId) params.set("orden_id", search.orderId)
      if (search.preferHora) params.set("prefer_hora", search.preferHora)
      if (search.ignoreAsignacionId) params.set("ignore_asignacion_id", search.ignoreAsignacionId)

      const res = await fetch(`${endpoint}?${params.toString()}`, {
        credentials: (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin",
      })

      const ct = res.headers.get("content-type") || ""
      const bodyText = await res.text().catch(() => "")
      if (!res.ok) {
        throw new Error(bodyText || `Error ${res.status}`)
      }
      if (!ct.includes("application/json")) {
        throw new Error(bodyText || `Respuesta no JSON (Content-Type: ${ct})`)
      }
      try {
        return JSON.parse(bodyText)
      } catch {
        throw new Error("No se pudo parsear la respuesta JSON de disponibilidad")
      }
    },
  })

  const slots: Array<{ hora_inicio: string; hora_fin: string; estado: "valido" | "advertencia" | string }> =
    normalizeResponse(data)

  // Mejor alternativa (si el back la aporta como mejor_alternativa o alternativa)
  const alternativa = useMemo(() => {
    const altRaw = data?.mejor_alternativa ?? data?.alternativa
    if (!altRaw) return null
    const toHHmm = (t: any) => (typeof t === "string" ? t.slice(0, 5) : String(t ?? "").slice(0, 5))
    return {
      fecha: altRaw.fecha ?? data?.fecha_sugerida ?? null, // si el back no envía fecha, quedará null
      hora_inicio: toHHmm(altRaw.hora_inicio ?? altRaw.hora),
      zona_id: String(altRaw.zona_id ?? data?.zona_id ?? zonaId ?? ""),
    }
  }, [data, zonaId])

  const total = slots.length
  const totalValido = slots.filter((s) => s.estado === "valido").length
  const totalAdvertencia = slots.filter((s) => s.estado === "advertencia").length

  const cols = useBreakpointValue({ base: 2, sm: 3, md: 4, lg: 6, xl: 8 }) ?? 4

  const estadoColors: Record<string, string> = {
    valido: "#10b981",
    advertencia: "#f59e0b",
    otro: "#d1d5db",
  }

  const openCreateAt = (horaHHmm: string, fechaOverride?: string) => {
    if (!search?.orderId) {
      showErrorToast(
        "Para crear una asignación desde disponibilidad, selecciona primero una orden."
      )
      return
    }
    navigate({
      to: "/$dominio/planning/new",
      params: { dominio: dominio! },
      search: {
        fecha: fechaOverride || fecha,
        hora: horaHHmm,
        zonaId: zonaId,
        // tipoServicioId puede omitirse si viene de la orden
        tipoServicioId: tipoServicioId || undefined,
        orderId: search.orderId,
      },
    })
  }

  const clearFilters = () => {
    methods.setValue("zona_id", "")
    methods.setValue("tipo_servicio_id", "")
    methods.setValue("fecha", new Date().toISOString().slice(0, 10))
  }

  return (
    <Container maxW="full" py={6}>
      <Flex align="center" justify="space-between" mb={2}>
        <Heading size="lg">Disponibilidad</Heading>
        {calculoHint && (
          <Tag.Root variant="subtle" size="sm" colorPalette="blue">
            <Tag.Label>{calculoHint}</Tag.Label>
          </Tag.Root>
        )}
      </Flex>
      <Text mb={4}>Consulta de horas disponibles por fecha y zona (añade tipo de servicio u orden según el caso).</Text>

      {/* Orden asociada (contexto) */}
      {search.orderId && (
        <Box mb={4} borderWidth="1px" borderRadius="lg" bg="white" p={3}>
          {loadingOrden ? (
            <Flex justify="center"><Spinner size="sm" /></Flex>
          ) : !orden ? (
            <Text>Orden no encontrada</Text>
          ) : (
            <Flex align="center" justify="space-between" gap={3}>
              <Box>
                <Heading size="sm" mb={1}>Orden asociada #{String(orden.id).slice(-6)}</Heading>
                <Text color="fg.muted">
                  Cliente: {(orden as any)?.cliente?.nombre ?? "—"} · Dirección: {(orden as any)?.direccion?.etiqueta ?? "—"}
                </Text>
              </Box>
              <HStack gap={2}>
                <Button
                  size="sm"
                  variant="subtle"
                  onClick={() =>
                    navigate({
                      to: "/$dominio/planning/orders/$id",
                      params: { dominio: dominio!, id: String(orden.id) },
                    })
                  }
                >
                  Ver orden
                </Button>
              </HStack>
            </Flex>
          )}
        </Box>
      )}

      <FormProvider {...methods}>
        {/* Filtros en una sola línea con scroll horizontal si no caben */}
        <Box overflowX="auto" mb={4}>
          <HStack gap={3} align="end" wrap="nowrap" minW="max-content" pr={2}>
            {/* ZONA */}
            <Field required label="Zona">
              {loadingZonas ? (
                <Flex justify="center" minW="260px"><Spinner /></Flex>
              ) : (
                <Box minW="260px">
                  <NativeSelect.Root size="md">
                    <NativeSelect.Field
                      value={zonaId ?? ""}
                      onChange={(e) => setValue("zona_id", e.target.value)}
                      aria-required
                    >
                      {zonaOptions.map((o) => (
                        <option key={o.id} value={o.id}>{o.descripcion}</option>
                      ))}
                    </NativeSelect.Field>
                    <NativeSelect.Indicator />
                  </NativeSelect.Root>
                </Box>
              )}
            </Field>

            {/* TIPO DE SERVICIO (opcional si vienes desde una orden) */}
            <Field label="Tipo de servicio (opcional si re-agendas)">
              {loadingServicios ? (
                <Flex justify="center" minW="260px"><Spinner /></Flex>
              ) : (
                <Box minW="260px">
                  <NativeSelect.Root size="md">
                    <NativeSelect.Field
                      value={tipoServicioId ?? ""}
                      onChange={(e) => setValue("tipo_servicio_id", e.target.value)}
                    >
                      {servicioOptions.map((o) => (
                        <option key={o.id} value={o.id}>{o.descripcion}</option>
                      ))}
                    </NativeSelect.Field>
                    <NativeSelect.Indicator />
                  </NativeSelect.Root>
                </Box>
              )}
            </Field>

            {/* FECHA */}
            <Field required label="Fecha">
              <Box minW="180px">
                <input
                  type="date"
                  value={fecha}
                  onChange={(e) => setValue("fecha", e.target.value)}
                  style={{ padding: 8, borderRadius: 6, border: "1px solid var(--chakra-colors-border)", width: "100%" }}
                />
              </Box>
            </Field>

            <Button onClick={() => refetch()} disabled={!enabled} loading={isFetching}>
              Refrescar
            </Button>

            <Button variant="subtle" onClick={clearFilters}>
              Limpiar filtros
            </Button>
          </HStack>
        </Box>
      </FormProvider>

      {/* Leyenda */}
      <HStack gap={6} mb={4} wrap="wrap">
        <Flex align="center" gap={2}>
          <Box w="14px" h="14px" bg={estadoColors.valido} borderRadius="2px" />
          <Text fontSize="sm">Válido</Text>
        </Flex>
        <Flex align="center" gap={2}>
          <Box w="14px" h="14px" bg={estadoColors.advertencia} borderRadius="2px" />
          <Text fontSize="sm">Advertencia</Text>
        </Flex>
      </HStack>

      {/* KPIs */}
      <Grid templateColumns={{ base: "repeat(1, 1fr)", sm: "repeat(3, 1fr)" }} gap={4} mb={4}>
        <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg">
          <Stat.Label>Total slots</Stat.Label>
          <Stat.ValueText>{enabled ? total : "-"}</Stat.ValueText>
          <Stat.HelpText>{fecha || "-"}</Stat.HelpText>
        </Stat.Root>
        <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg">
          <Stat.Label>Válidos</Stat.Label>
          <Stat.ValueText>{enabled ? totalValido : "-"}</Stat.ValueText>
          <Stat.HelpText>Disponibles sin conflictos</Stat.HelpText>
        </Stat.Root>
        <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg">
          <Stat.Label>Advertencias</Stat.Label>
          <Stat.ValueText>{enabled ? totalAdvertencia : "-"}</Stat.ValueText>
          <Stat.HelpText>Revisar antes de asignar</Stat.HelpText>
        </Stat.Root>
      </Grid>

      {/* Mejor alternativa (si la hay) */}
      {!isLoading && alternativa && (
        <Box mb={4} borderWidth="1px" borderRadius="lg" bg="white" p={3}>
          <HStack gap={3}>
            <Heading size="sm">Mejor alternativa:</Heading>
            <Text color="fg.muted">
              Te sugerimos {alternativa.hora_inicio}
              {alternativa.fecha ? ` el ${moment(alternativa.fecha).format("ddd D MMM YYYY")}` : ""}.
            </Text>
            {alternativa.fecha && (
              <Button
                size="sm"
                variant="subtle"
                onClick={() => setValue("fecha", alternativa.fecha!)}
              >
                Ver ese día
              </Button>
            )}
            <Button
              size="sm"
              onClick={() =>
                openCreateAt(alternativa.hora_inicio, alternativa.fecha || undefined)
              }
            >
              Usar esta hora
            </Button>
          </HStack>
        </Box>
      )}


      {/* Estado de carga/errores / resultados */}
      {!enabled ? (
        <Box border="1px dashed var(--chakra-colors-border)" p={6} borderRadius="lg">
          Selecciona zona y fecha, y añade tipo de servicio u orden para ver la disponibilidad.
        </Box>
      ) : isLoading ? (
        <Flex justify="center" py={10}><Spinner size="lg" /></Flex>
      ) : error ? (
        <Box border="1px solid var(--chakra-colors-red-200)" p={4} borderRadius="lg" bg="red.50">
          <Text fontWeight="bold" mb={1}>Error obteniendo disponibilidad</Text>
          <Text fontSize="sm">{(error as any)?.message ?? "Intenta de nuevo más tarde."}</Text>
        </Box>
      ) : slots.length === 0 ? (
        <Box border="1px solid var(--chakra-colors-border)" p={6} borderRadius="lg">
          No hay horas disponibles para los filtros seleccionados.
        </Box>
      ) : (
        <>
          <Grid templateColumns={`repeat(${cols}, minmax(0, 1fr))`} gap={3}>
            {slots.map((b, idx) => {
              const color =
                (b.estado === "valido" && estadoColors.valido) ||
                (b.estado === "advertencia" && estadoColors.advertencia) ||
                estadoColors.otro
              return (
                <GridItem key={`${b.hora_inicio}-${idx}`}>
                  <Box
                    border="1px solid var(--chakra-colors-border)"
                    borderRadius="lg"
                    p={3}
                    cursor="pointer"
                    _hover={{ transform: "translateY(-1px)", boxShadow: "sm" }}
                    onClick={() => openCreateAt(b.hora_inicio)}
                  >
                    <Flex justify="space-between" align="center" mb={1}>
                      <Text fontWeight="bold" fontSize="md">{b.hora_inicio}</Text>
                      <Box w="10px" h="10px" borderRadius="full" bg={color} />
                    </Flex>
                    <Text fontSize="sm" color="fg.muted">
                      hasta {b.hora_fin} • {b.estado}
                    </Text>
                  </Box>
                </GridItem>
              )
            })}
          </Grid>

          <Flex justify="flex-end" mt={4}>
            <Button
              variant="subtle"
              onClick={() =>
                navigate({
                  to: "/$dominio/planning/calendar",
                  params: { dominio: dominio! },
                })
              }
            >
              Ir al calendario
            </Button>
          </Flex>
        </>
      )}
    </Container>
  )
}

export default PantallaDisponibilidad
