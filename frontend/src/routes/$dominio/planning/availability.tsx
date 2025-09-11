// src/routes/$dominio/planning/availability.tsx
import { useMemo, useEffect, useState } from "react"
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
import { useQuery } from "@tanstack/react-query"
import { DominioLayoutRoute } from "../_layout"
import { ServiciosService, ZonasGeograficasService, OpenAPI, OrdenServicioService } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { Field } from "@/components/ui/field"
import { useForm, FormProvider } from "react-hook-form"
import { useDominio } from "@/hooks/useDominio"
import moment from "moment"
import "moment/locale/es"

type FiltroValues = {
  zona_id: string
  tipo_servicio_id: string
  fecha: string // YYYY-MM-DD
}
type Festivo = {
  id: string
  zona_id: string | null
  fecha?: string | null
  recurrente?: boolean
  dia?: number | null
  mes?: number | null
  descripcion?: string | null
  activo?: boolean | null
}

moment.locale("es")

export const DominioPlanningAvailabilityRoute = createRoute({
  path: "/planning/availability",
  getParentRoute: () => DominioLayoutRoute,
  component: PantallaDisponibilidad,
  validateSearch: (search: Record<string, unknown>) => ({
    zonaId: (search.zonaId as string) ?? "",
    servicioId: (search.servicioId as string) ?? "",
    fecha: (search.fecha as string) ?? "",
    orderId: (search.orderId as string) ?? "",
    preferHora: (search.preferHora as string) ?? "",
    ignoreAsignacionId: (search.ignoreAsignacionId as string) ?? "",
  }),
})

function PantallaDisponibilidad() {
  const dominio = useDominio()
  const navigate = useNavigate()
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

  useEffect(() => {
    if (search.zonaId) setValue("zona_id", search.zonaId)
    if (search.servicioId) setValue("tipo_servicio_id", search.servicioId)
    if (search.fecha) setValue("fecha", search.fecha)
  }, [search.zonaId, search.servicioId, search.fecha, setValue])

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

  const zonaActual = useMemo(
    () => (zonas ?? []).find((z: any) => String(z.id) === String(zonaId)),
    [zonas, zonaId]
  )

  // Festivos de la zona (para calcular si la zona está cerrada ese día)
  const { data: festivosZona } = useQuery({
    queryKey: ["festivos-zona", zonaId],
    enabled: Boolean(zonaId),
    queryFn: async () => {
      const base = (OpenAPI as any)?.BASE || ""
      const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"
      const url = `${String(base).replace(/\/$/, "")}/festivos/?zona_id=${zonaId}`
      const resp = await fetch(url, { credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      return (await resp.json()) as Festivo[]
    },
    staleTime: 60_000,
  })

  const esDiaFestivoSeleccionado = useMemo(() => {
    if (!fecha || !festivosZona) return false
    const d = new Date(`${fecha}T00:00:00`)
    const day = d.getDate()
    const month = d.getMonth() + 1
    return (festivosZona ?? []).some((f) => {
      if (f.recurrente) return Number(f.dia) === day && Number(f.mes) === month
      return f.fecha === fecha
    })
  }, [fecha, festivosZona])

  const isZonaCerrada = useMemo(() => {
    if (!zonaActual || !fecha) return false
    const d = new Date(`${fecha}T00:00:00`)
    const dow = d.getDay() // 0=domingo ... 6=sábado
    const sabadoHabil = (zonaActual as any)?.sabado_habil ?? false
    const domingoHabil = (zonaActual as any)?.domingo_habil ?? false
    const festivoHabil = (zonaActual as any)?.festivo_habil ?? false

    if (dow === 6 && !sabadoHabil) return true
    if (dow === 0 && !domingoHabil) return true
    if (esDiaFestivoSeleccionado && !festivoHabil) return true
    return false
  }, [zonaActual, fecha, esDiaFestivoSeleccionado])

  const zonaOptions = useMemo(
    () => [{ id: "", descripcion: "Selecciona una zona" }, ...(zonas ?? []).map((z: any) => ({ id: String(z.id), descripcion: z.nombre }))],
    [zonas]
  )
  const servicioOptions = useMemo(
    () => [
      { id: "", descripcion: "Selecciona un servicio" },
      ...(servicios ?? [])
        .filter((s: any) => (s as any)?.activo !== false) // solo activos
        .map((s: any) => ({ id: String(s.id), descripcion: s.nombre })),
    ],
    [servicios]
  )

  const { data: orden, isLoading: loadingOrden } = useQuery({
    queryKey: ["orden", search.orderId],
    enabled: Boolean(search.orderId),
    queryFn: () => OrdenServicioService.ordenServicioObtenerOrdenServicio(String(search.orderId)),
    staleTime: 60_000,
  })

  const calculoHint = useMemo(() => {
    if (search.orderId && !tipoServicioId) return "Usando duración de la orden (servicio más largo + buffer)"
    if (search.orderId && tipoServicioId) return "Usando orden + tipo de servicio; se prioriza la orden al calcular"
    if (!search.orderId && tipoServicioId) return "Usando duración del tipo de servicio"
    return ""
  }, [search.orderId, tipoServicioId])

  const toHHmm = (t: any) => {
    if (typeof t === "string") return t.slice(0, 5)
    try { return String(t).slice(0, 5) } catch { return "--:--" }
  }

  const normalizeResponse = (data: any) => {
    if (!data) return []
    if (Array.isArray(data.slots)) {
      return data.slots
        .filter((s: any) => s.capacidad_cumplida)
        .map((s: any) => ({
          hora_inicio: toHHmm(s.hora_inicio),
          hora_fin: toHHmm(s.hora_fin),
          estado: s.motivos && s.motivos.length ? "advertencia" : "valido",
        }))
    }
    if (Array.isArray(data.disponibilidad)) {
      return data.disponibilidad.map((b: any) => ({
        hora_inicio: b.hora_inicio,
        hora_fin: b.hora_fin,
        estado: b.estado ?? "valido",
      }))
    }
    return []
  }

  const getMejorAlternativa = (data: any) => {
    if (!data?.mejor_alternativa) return null
    const alt = data.mejor_alternativa
    const altFecha =
      data?.mejor_alternativa_fecha ||
      data?.fecha_alternativa ||
      alt?.fecha ||
      data?.mejor_fecha ||
      null
    return {
      hora_inicio: toHHmm(alt?.hora_inicio),
      hora_fin: toHHmm(alt?.hora_fin),
      fecha: altFecha as string | null,
    }
  }

  // ⛔ Evitar la búsqueda de slots cuando la zona está cerrada
  const enabled = Boolean(zonaId && fecha && (tipoServicioId || search.orderId) && !isZonaCerrada)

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
      if (!res.ok) throw new Error(bodyText || `Error ${res.status}`)
      if (!ct.includes("application/json")) throw new Error(bodyText || `Respuesta no JSON (Content-Type: ${ct})`)
      try { return JSON.parse(bodyText) } catch { throw new Error("No se pudo parsear la respuesta JSON de disponibilidad") }
    },
  })

  // 🔒 Si la zona está cerrada, forzamos slots vacíos aunque quede "data" previa en cache
  const slots: Array<{ hora_inicio: string; hora_fin: string; estado: "valido" | "advertencia" | string }> =
    useMemo(() => (isZonaCerrada ? [] : normalizeResponse(data)), [data, isZonaCerrada])

  const mejorAlternativa = useMemo(() => (isZonaCerrada ? null : getMejorAlternativa(data)), [data, isZonaCerrada])

  const [visibleCount, setVisibleCount] = useState(10)
  useEffect(() => { setVisibleCount(10) }, [zonaId, tipoServicioId, fecha, search.orderId])
  const visibleSlots = useMemo(() => slots.slice(0, visibleCount), [slots, visibleCount])
  const hasMore = visibleCount < slots.length

  const total = slots.length
  const totalValido = slots.filter((s) => s.estado === "valido").length
  const totalAdvertencia = slots.filter((s) => s.estado === "advertencia").length

  const cols = useBreakpointValue({ base: 2, sm: 3, md: 4, lg: 6, xl: 8 }) ?? 4

  const estadoColors: Record<string, string> = {
    valido: "#10b981",
    advertencia: "#f59e0b",
    otro: "#d1d5db",
  }

  // ✅ Si NO hay orderId, navegar al wizard de nueva orden
  const openCreateAt = (horaHHmm: string, fechaOverride?: string) => {
    if (search?.orderId) {
      navigate({
        to: "/$dominio/planning/new",
        params: { dominio: dominio! },
        search: {
          fecha: fechaOverride || fecha,
          hora: horaHHmm,
          zonaId: zonaId,
          tipoServicioId: tipoServicioId || undefined,
          orderId: search.orderId,
        },
      })
    } else {
      navigate({
        to: "/$dominio/planning/orders/new",
        params: { dominio: dominio! },
        search: {
          zonaId: zonaId,
          servicioId: tipoServicioId || "",
          fecha: fechaOverride || fecha,
          hora: horaHHmm,
        },
      })
    }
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
        <Box overflowX="auto" mb={4}>
          <HStack gap={3} align="end" wrap="nowrap" minW="max-content" pr={2}>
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

            <Field label="Tipo de servicio">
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

      {/* Aviso de zona cerrada (como en dashboard) */}
      {Boolean(zonaId && fecha) && isZonaCerrada && (
        <Box p={4} mb={4} border="1px solid var(--chakra-colors-yellow-200)" bg="yellow.50" borderRadius="lg">
          <Text fontWeight="semibold">
            La zona <b>{(zonaActual as any)?.nombre ?? zonaId}</b> está cerrada el {fecha}.
          </Text>
          <Text fontSize="sm" color="gray.700">
            Cambia la fecha o selecciona otra zona para ver horas disponibles.
          </Text>
        </Box>
      )}

      <HStack gap={6} mb={4} wrap="wrap">
        <Flex align="center" gap={2}>
          <Box w="14px" h="14px" bg="#10b981" borderRadius="2px" />
          <Text fontSize="sm">Válido</Text>
        </Flex>
        <Flex align="center" gap={2}>
          <Box w="14px" h="14px" bg="#f59e0b" borderRadius="2px" />
          <Text fontSize="sm">Advertencia</Text>
        </Flex>
      </HStack>

      <Grid templateColumns={{ base: "repeat(1, 1fr)", sm: "repeat(3, 1fr)" }} gap={4} mb={4}>
        <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg">
          <Stat.Label>Total slots</Stat.Label>
          {/* ⛔ Cuando la zona está cerrada, mostramos "-" y no el valor previo */}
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

      {!Boolean(zonaId && fecha && (tipoServicioId || search.orderId)) ? (
        <Box border="1px dashed var(--chakra-colors-border)" p={6} borderRadius="lg">
          Selecciona zona y fecha, y añade tipo de servicio u orden para ver la disponibilidad.
        </Box>
      ) : isZonaCerrada ? (
        <Box border="1px solid var(--chakra-colors-border)" p={6} borderRadius="lg">
          La zona está cerrada para la fecha seleccionada.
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
            {visibleSlots.map((b, idx) => {
              const color =
                (b.estado === "valido" && "#10b981") ||
                (b.estado === "advertencia" && "#f59e0b") ||
                "#d1d5db"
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

          {hasMore && (
            <Flex justify="center" mt={3}>
              <Button
                variant="subtle"
                onClick={() => setVisibleCount(c => Math.min(c + 10, slots.length))}
              >
                Mostrar más ({Math.min(slots.length - visibleCount, 10)} más)
              </Button>
            </Flex>
          )}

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
