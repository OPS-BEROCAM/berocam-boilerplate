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
  Spinner,
  Stat,
  Text,
  useBreakpointValue,
  Tag,
  Collapsible,
  Popover,
  Input,
  Icon,
} from "@chakra-ui/react"
import { createRoute, useNavigate, redirect } from "@tanstack/react-router"
import { useQuery } from "@tanstack/react-query"
import { DominioLayoutRoute } from "../_layout"
import {
  ServiciosService,
  ZonasGeograficasService,
  OpenAPI,
  OrdenServicioService,
  OpcionesServicioService,
  type UserPublic,
} from "@/client"
import { useForm, FormProvider } from "react-hook-form"
import { useDominio } from "@/hooks/useDominio"
import moment from "moment"
import "moment/locale/es"
import { useTranslation } from "react-i18next"
import {
  RouteTemplate,
  isRouteAllowedForRole,
  mapRawRole,
  getHomeRouteForRole,
} from "@/security/rolePermissions"
import {
  FiChevronDown,
  FiSearch,
  FiEye,
  FiEyeOff,
} from "react-icons/fi"

type FiltroValues = {
  zona_id: string
  tipo_servicio_id: string
  opcion_servicio_id?: string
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
  beforeLoad: ({ context, params }) => {
    const qc = context.queryClient
    const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
    const role = mapRawRole(currentUser?.role_name)

    if (!isRouteAllowedForRole(role, RouteTemplate.PLANNING_AVAILABILITY)) {
      const to = getHomeRouteForRole(role)
      throw redirect({
        to,
        params: { dominio: params.dominio },
        replace: true,
      })
    }
  },
  component: PantallaDisponibilidad,
  validateSearch: (search: Record<string, unknown>) => ({
    zonaId: (search.zonaId as string) ?? "",
    servicioId: (search.servicioId as string) ?? "",
    opcionId: (search.opcionId as string) ?? "",
    fecha: (search.fecha as string) ?? "",
    orderId: (search.orderId as string) ?? "",
    preferHora: (search.preferHora as string) ?? "",
    ignoreAsignacionId: (search.ignoreAsignacionId as string) ?? "",
  }),
})

function SingleSelectFilter({
  label,
  placeholder = "Selecciona...",
  searchPlaceholder = "Buscar...",
  noResultsLabel = "Sin resultados",
  clearLabel = "Limpiar",
  doneLabel = "Hecho",
  options,
  value,
  onChange,
  minW = "260px",
}: {
  label: string
  placeholder?: string
  searchPlaceholder?: string
  noResultsLabel?: string
  clearLabel?: string
  doneLabel?: string
  options: { id: string; descripcion: string }[]
  value: string
  onChange: (val: string) => void
  minW?: string | number
}) {
  const [query, setQuery] = useState("")

  const filtered = useMemo(
    () =>
      options.filter((o) =>
        o.descripcion.toLowerCase().includes(query.toLowerCase()),
      ),
    [options, query],
  )

  const selectedLabel = useMemo(() => {
    const found = options.find((o) => o.id === value)
    return found?.descripcion ?? ""
  }, [options, value])

  return (
    <Box minW={minW} whiteSpace="normal">
      <Text mb={1} color="gray.600" fontSize="sm">
        {label}
      </Text>

      <Popover.Root>
        <Popover.Trigger>
          <Button variant="outline" size="md" w="full">
            <HStack w="full" justify="space-between">
              <Text
                color={value ? "inherit" : "gray.500"}
                css={{
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                  display: "block",
                  maxWidth: "calc(100% - 18px)",
                }}
              >
                {value ? selectedLabel : placeholder}
              </Text>
              <Icon as={FiChevronDown} />
            </HStack>
          </Button>
        </Popover.Trigger>

        <Popover.Positioner>
          <Popover.Content w={{ base: "xs", sm: "sm", md: "md" }}>
            <Popover.Body>
              <HStack mb={2}>
                <Icon as={FiSearch} />
                <Input
                  size="sm"
                  placeholder={searchPlaceholder}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  borderColor="gray.300"
                />
              </HStack>

              <Box maxH="240px" overflowY="auto" pr={1}>
                {filtered.length === 0 ? (
                  <Text color="gray.500" fontSize="sm">
                    {noResultsLabel}
                  </Text>
                ) : (
                  filtered.map((opt) => {
                    const checked = value === opt.id
                    return (
                      <Box
                        key={opt.id}
                        py={1}
                        px={2}
                        borderRadius="md"
                        _hover={{ bg: "gray.50" }}
                        cursor="pointer"
                        onClick={() => onChange(opt.id)}
                      >
                        <HStack gap={2}>
                          <input
                            type="radio"
                            name={`single-select-${label}`}
                            checked={checked}
                            onChange={() => onChange(opt.id)}
                          />
                          <Text fontSize="sm">{opt.descripcion}</Text>
                        </HStack>
                      </Box>
                    )
                  })
                )}
              </Box>

              <HStack mt={3} justify="space-between">
                <Button size="xs" variant="ghost" onClick={() => onChange("")}>
                  {clearLabel}
                </Button>
                <Popover.CloseTrigger asChild>
                  <Button size="xs" variant="subtle">
                    {doneLabel}
                  </Button>
                </Popover.CloseTrigger>
              </HStack>
            </Popover.Body>
          </Popover.Content>
        </Popover.Positioner>
      </Popover.Root>
    </Box>
  )
}

function PantallaDisponibilidad() {
  const { t } = useTranslation("$dominio")
  const dominio = useDominio()
  const navigate = useNavigate()
  const search = DominioPlanningAvailabilityRoute.useSearch() as {
    zonaId?: string
    servicioId?: string
    opcionId?: string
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
      opcion_servicio_id: "",
      fecha: new Date().toISOString().slice(0, 10),
    },
  })
  const { watch, setValue } = methods
  const zonaId = watch("zona_id")
  const tipoServicioId = watch("tipo_servicio_id")
  const fecha = watch("fecha")

  const [filtersOpen, setFiltersOpen] = useState(true)

  useEffect(() => {
    if (search.zonaId) setValue("zona_id", search.zonaId)
    if (search.servicioId) setValue("tipo_servicio_id", search.servicioId)
    if (search.opcionId) setValue("opcion_servicio_id", search.opcionId)
    if (search.fecha) setValue("fecha", search.fecha)
  }, [search.zonaId, search.servicioId, search.opcionId, search.fecha, setValue])

  const opcionServicioId = watch("opcion_servicio_id")
  const [opcionesServicio, setOpcionesServicio] = useState<any[]>([])
  const [loadingOpciones, setLoadingOpciones] = useState(false)

  useEffect(() => {
    let cancel = false
    setOpcionesServicio([])
    // limpiar opción si cambia el servicio
    setValue("opcion_servicio_id", "")

    if (!tipoServicioId) return

      ; (async () => {
        setLoadingOpciones(true)
        try {
          const data =
            await OpcionesServicioService.opcionesServicioListarOpcionesPorServicio(
              tipoServicioId,
            )
          if (!cancel) {
            const arr = Array.isArray(data) ? data : []
            setOpcionesServicio(arr)
            // si venía precargada y existe en el catálogo, respétala
            if (search.opcionId && arr.some((o) => String(o.id) === String(search.opcionId))) {
              setValue("opcion_servicio_id", String(search.opcionId))
            }
          }
        } catch {
          if (!cancel) setOpcionesServicio([])
        } finally {
          if (!cancel) setLoadingOpciones(false)
        }
      })()

    return () => {
      cancel = true
    }
  }, [tipoServicioId, setValue, search.opcionId])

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
    [zonas, zonaId],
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
    () => (zonas ?? []).map((z: any) => ({ id: String(z.id), descripcion: z.nombre })),
    [zonas],
  )

  const servicioOptions = useMemo(
    () =>
      (servicios ?? [])
        .filter((s: any) => (s as any)?.activo !== false) // solo activos
        .map((s: any) => ({ id: String(s.id), descripcion: s.nombre })),
    [servicios],
  )

  const opcionOptions = useMemo(
    () =>
      (opcionesServicio ?? []).map((o: any) => ({
        id: String(o.id),
        descripcion: `${o.descripcion ?? o.nombre ?? o.id}${o?.activo === false ? " · (inactiva)" : ""}`,
      })),
    [opcionesServicio],
  )

  const { data: orden, isLoading: loadingOrden } = useQuery({
    queryKey: ["orden", search.orderId],
    enabled: Boolean(search.orderId),
    queryFn: () =>
      OrdenServicioService.ordenServicioObtenerOrdenServicio(String(search.orderId)),
    staleTime: 60_000,
  })

  const calculoHint = useMemo(() => {
    if (search.orderId && !tipoServicioId)
      return t("planningAvailability.calculationHint.fromOrderOnly")
    if (search.orderId && tipoServicioId)
      return t("planningAvailability.calculationHint.fromOrderAndService")
    if (!search.orderId && tipoServicioId && opcionServicioId)
      return t("planningAvailability.calculationHint.fromServiceOption")
    if (!search.orderId && tipoServicioId)
      return t("planningAvailability.calculationHint.fromService")
    return ""
  }, [search.orderId, tipoServicioId, opcionServicioId, t])

  const toHHmm = (tVal: any) => {
    if (typeof tVal === "string") return tVal.slice(0, 5)
    try {
      return String(tVal).slice(0, 5)
    } catch {
      return "--:--"
    }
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

  // 👇 si el servicio tiene opciones y no hay orderId, exigimos opción para buscar
  const requiresOption =
    !search.orderId && !!tipoServicioId && (opcionesServicio ?? []).length > 0

  const hasMinFilters = Boolean(
    zonaId &&
    fecha &&
    (search.orderId ||
      (tipoServicioId && (!requiresOption || opcionServicioId))),
  )

  // ⛔ Evitar la búsqueda de slots cuando la zona está cerrada
  const enabled = hasMinFilters && !isZonaCerrada

  const { data, isLoading, isFetching, error, refetch } = useQuery({
    queryKey: [
      "disponibilidad",
      zonaId,
      tipoServicioId,
      opcionServicioId || undefined,
      fecha,
      search.orderId || undefined,
      search.preferHora || undefined,
      search.ignoreAsignacionId || undefined,
    ],
    enabled,
    staleTime: 60_000,
    refetchOnWindowFocus: false,
    retry: 1,
    queryFn: async ({ signal }) => {
      const base: string = (OpenAPI as any)?.BASE || ""
      const endpoint = `${base?.replace(/\/$/, "")}/disponibilidad/`

      const params = new URLSearchParams()
      params.set("zona_id", zonaId)
      params.set("fecha", fecha)
      params.set("limit", "10") // limitar a 10 slots para no saturar la UI
      if (tipoServicioId) params.set("tipo_servicio_id", tipoServicioId)
      if (opcionServicioId) params.set("opcion_servicio_id", opcionServicioId)
      if (search.orderId) params.set("orden_id", search.orderId)
      if (search.preferHora) params.set("prefer_hora", search.preferHora)
      if (search.ignoreAsignacionId)
        params.set("ignore_asignacion_id", search.ignoreAsignacionId)
      const res = await fetch(`${endpoint}?${params.toString()}`, {
        credentials: (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin",
        signal,
      })

      const ct = res.headers.get("content-type") || ""
      const bodyText = await res.text().catch(() => "")
      if (!res.ok) throw new Error(bodyText || `Error ${res.status}`)
      try {
        return JSON.parse(bodyText)
      } catch {
        if (!ct.includes("application/json")) {
          throw new Error(
            t("planningAvailability.error.responseNonJson", { contentType: ct }),
          )
        }
        throw new Error(t("planningAvailability.error.parseError"))
      }
    },
  })

  // 🔒 Si la zona está cerrada, forzamos slots vacíos aunque quede "data" previa en cache
  const slots: Array<{
    hora_inicio: string
    hora_fin: string
    estado: "valido" | "advertencia" | string
  }> = useMemo(
    () => (isZonaCerrada ? [] : normalizeResponse(data)),
    [data, isZonaCerrada],
  )

  // Contadores
  const [visibleCount, setVisibleCount] = useState(10)
  useEffect(() => {
    setVisibleCount(10)
  }, [zonaId, tipoServicioId, fecha, search.orderId])
  const visibleSlots = useMemo(() => slots.slice(0, visibleCount), [slots, visibleCount])
  const hasMore = visibleCount < slots.length

  const total = slots.length
  const totalValido = slots.filter((s) => s.estado === "valido").length
  const totalAdvertencia = slots.filter((s) => s.estado === "advertencia").length

  const cols = useBreakpointValue({ base: 2, sm: 3, md: 4, lg: 6, xl: 8 }) ?? 4

  // Si NO hay orderId, navegar al wizard de nueva orden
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
          opcionId: opcionServicioId || undefined,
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
          opcionId: opcionServicioId || "",
          fecha: fechaOverride || fecha,
          hora: horaHHmm,
        },
      })
    }
  }

  const clearFilters = () => {
    methods.setValue("zona_id", "")
    methods.setValue("tipo_servicio_id", "")
    methods.setValue("opcion_servicio_id", "")
    methods.setValue("fecha", new Date().toISOString().slice(0, 10))
  }

  // ⚠️ no mostrar error si es una cancelación
  const isAbortError =
    (error as any)?.name === "AbortError" ||
    /aborted/i.test(String((error as any)?.message || ""))

  // Etiquetas legibles para avisos del día
  const avisosDiaTexto = useMemo(() => {
    const map: Record<string, string> = {
      sabado_no_habil: t("planningAvailability.dayWarnings.saturdayNotEnabled"),
      domingo_no_habil: t("planningAvailability.dayWarnings.sundayNotEnabled"),
      festivo_no_habil: t("planningAvailability.dayWarnings.holidayNotEnabled"),
    }
    const keys: string[] = Array.isArray((data as any)?.avisos_dia)
      ? (data as any).avisos_dia
      : []
    return keys.map((k) => map[k] || k).join(" • ")
  }, [data, t])

  return (
    <Container maxW="full" pb={6}>
      <Flex align="center" justify="space-between" mb={2}>
        <Heading size="lg">{t("planningAvailability.title")}</Heading>
        {calculoHint && (
          <Tag.Root variant="subtle" size="sm" colorPalette="blue">
            <Tag.Label>{calculoHint}</Tag.Label>
          </Tag.Root>
        )}
      </Flex>
      <Text mb={4}>{t("planningAvailability.subtitle")}</Text>

      {search.orderId && (
        <Box mb={4} borderWidth="1px" borderRadius="lg" bg="white" p={3}>
          {loadingOrden ? (
            <Flex justify="center">
              <Spinner size="sm" />
            </Flex>
          ) : !orden ? (
            <Text>{t("planningAvailability.order.notFound")}</Text>
          ) : (
            <Flex align="center" justify="space-between" gap={3}>
              <Box>
                <Heading size="sm" mb={1}>
                  {t("planningAvailability.order.associatedTitle", {
                    id: String(orden.id).slice(-6),
                  })}
                </Heading>
                <Text color="fg.muted">
                  {t("planningAvailability.order.clientAndAddress", {
                    client: (orden as any)?.cuenta?.nombre ?? "—",
                    address: (orden as any)?.direccion?.etiqueta ?? "—",
                  })}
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
                  {t("planningAvailability.order.viewOrder")}
                </Button>
              </HStack>
            </Flex>
          )}
        </Box>
      )}

      {/* Filtros estilo dashboard (dropdown con search + radio) */}
      <FormProvider {...methods}>
        <Box mb={4} borderWidth="1px" borderRadius="lg" bg="white">
          <Box p={3}>
            <HStack w="full" align="center">
              <Text color="fg.muted">
                {t("planningAvailability.filters.summary", {
                  defaultValue: "Filtros",
                })}
              </Text>

              <Button
                ml="auto"
                size="sm"
                variant="ghost"
                onClick={() => setFiltersOpen((v) => !v)}
              >
                <HStack gap={2}>
                  <Icon as={filtersOpen ? FiEyeOff : FiEye} />
                  <span>
                    {filtersOpen
                      ? t("planningAvailability.filters.hide", {
                        defaultValue: "Ocultar filtros",
                      })
                      : t("planningAvailability.filters.show", {
                        defaultValue: "Mostrar filtros",
                      })}
                  </span>
                </HStack>
              </Button>
            </HStack>

            <Collapsible.Root open={filtersOpen}>
              <Collapsible.Content>
                <Box
                  py={3}
                  overflowX={{ base: "auto", md: "visible" }}
                  css={{ "&::-webkit-scrollbar": { height: "6px" } }}
                >
                  <Flex align="end" gap={3} wrap="wrap" w="full">
                    {/* Filtros (pegados entre sí) */}
                    <HStack align="end" gap={3} wrap="wrap" flex="1 1 980px" minW="980px" overflowX="auto" css={{ "&::-webkit-scrollbar": { height: "6px" } }}>
                      {/* Zona */}
                      <SingleSelectFilter
                        label={t("planningAvailability.filters.zone")}
                        placeholder={t("planningAvailability.selects.zone")}
                        options={zonaOptions}
                        value={zonaId ?? ""}
                        onChange={(val) => setValue("zona_id", val)}
                        minW="260px"
                      />

                      {/* Tipo servicio */}
                      <SingleSelectFilter
                        label={t("planningAvailability.filters.serviceType")}
                        placeholder={t("planningAvailability.selects.service")}
                        options={servicioOptions}
                        value={tipoServicioId ?? ""}
                        onChange={(val) => setValue("tipo_servicio_id", val)}
                        minW="260px"
                      />

                      {/* Opción / tramo */}
                      {(opcionesServicio ?? []).length > 0 && (
                        <Box minW="260px">
                          <SingleSelectFilter
                            label={t("planningAvailability.filters.serviceOption")}
                            placeholder={t("planningAvailability.selects.serviceOption")}
                            options={opcionOptions}
                            value={opcionServicioId ?? ""}
                            onChange={(val) => setValue("opcion_servicio_id", val)}
                            minW="260px"
                          />
                        </Box>
                      )}

                      {/* Fecha (pegada a opción/tramo) */}
                      <Box w="190px" flexShrink={0}>
                        <Text mb={1} color="gray.600" fontSize="sm">
                          {t("planningAvailability.filters.date")}
                        </Text>
                        <input
                          type="date"
                          value={fecha}
                          onChange={(e) => setValue("fecha", e.target.value)}
                          style={{
                            padding: 10,
                            borderRadius: 6,
                            border: "1px solid var(--chakra-colors-border)",
                            width: "100%",
                          }}
                        />
                      </Box>
                    </HStack>

                    {/* Botones (al final, sin empujar la fecha) */}
                    <HStack gap={2} ml={{ base: 0, md: "auto" }} justify={{ base: "flex-start", md: "flex-end" }} flexShrink={0}>
                      <Button onClick={() => refetch()} disabled={!enabled} loading={isFetching}>
                        {t("planningAvailability.filters.refresh")}
                      </Button>

                      <Button variant="subtle" onClick={clearFilters}>
                        {t("planningAvailability.filters.clear")}
                      </Button>
                    </HStack>
                  </Flex>
                </Box>

              </Collapsible.Content>
            </Collapsible.Root>
          </Box>
        </Box>
      </FormProvider>

      {/* Aviso de zona cerrada (como en dashboard) */}
      {Boolean(zonaId && fecha) && isZonaCerrada && (
        <Box
          p={4}
          mb={4}
          border="1px solid var(--chakra-colors-yellow-200)"
          bg="yellow.50"
          borderRadius="lg"
        >
          <Text fontWeight="semibold">
            {t("planningAvailability.zoneClosed.title", {
              name: (zonaActual as any)?.nombre ?? zonaId,
              date: fecha,
            })}
          </Text>
          <Text fontSize="sm" color="gray.700">
            {t("planningAvailability.zoneClosed.description")}
          </Text>
        </Box>
      )}

      <HStack gap={6} mb={4} wrap="wrap">
        <Flex align="center" gap={2}>
          <Box w="14px" h="14px" bg="#10b981" borderRadius="2px" />
          <Text fontSize="sm">{t("planningAvailability.legend.valid")}</Text>
        </Flex>
        <Flex align="center" gap={2}>
          <Box w="14px" h="14px" bg="#f59e0b" borderRadius="2px" />
          <Text fontSize="sm">{t("planningAvailability.legend.warning")}</Text>
        </Flex>
      </HStack>

      <Grid
        templateColumns={{ base: "repeat(1, 1fr)", sm: "repeat(3, 1fr)" }}
        gap={4}
        mb={4}
      >
        {avisosDiaTexto && avisosDiaTexto.length > 0 && (
          <Box
            p={3}
            mb={3}
            border="1px solid var(--chakra-colors-yellow-200)"
            bg="yellow.50"
            borderRadius="lg"
          >
            <Text fontWeight="semibold" mb={1}>
              {t("planningAvailability.dayWarnings.title")}
            </Text>
            <Text fontSize="sm" color="gray.800">
              {avisosDiaTexto}
            </Text>
          </Box>
        )}

        <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg">
          <Stat.Label>{t("planningAvailability.stats.total.label")}</Stat.Label>
          <Stat.ValueText>{enabled ? total : "-"}</Stat.ValueText>
          <Stat.HelpText>{fecha || "-"}</Stat.HelpText>
        </Stat.Root>
        <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg">
          <Stat.Label>{t("planningAvailability.stats.valid.label")}</Stat.Label>
          <Stat.ValueText>{enabled ? totalValido : "-"}</Stat.ValueText>
          <Stat.HelpText>{t("planningAvailability.stats.valid.help")}</Stat.HelpText>
        </Stat.Root>
        <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg">
          <Stat.Label>{t("planningAvailability.stats.warning.label")}</Stat.Label>
          <Stat.ValueText>{enabled ? totalAdvertencia : "-"}</Stat.ValueText>
          <Stat.HelpText>{t("planningAvailability.stats.warning.help")}</Stat.HelpText>
        </Stat.Root>
      </Grid>

      {!hasMinFilters ? (
        <Box border="1px dashed var(--chakra-colors-border)" p={6} borderRadius="lg">
          {t("planningAvailability.emptyStates.selectFilters")}
        </Box>
      ) : isZonaCerrada ? (
        <Box border="1px solid var(--chakra-colors-border)" p={6} borderRadius="lg">
          {t("planningAvailability.emptyStates.zoneClosed")}
        </Box>
      ) : isLoading || isFetching ? (
        <Flex direction="column" align="center" justify="center" py={10} gap={3}>
          <Spinner size="lg" />
          <Text fontSize="sm" color="fg.muted" textAlign="center">
            {t("planningAvailability.loadingSlow")}
          </Text>
        </Flex>
      ) : error && !isAbortError ? (
        <Box
          border="1px solid var(--chakra-colors-red-200)"
          p={4}
          borderRadius="lg"
          bg="red.50"
        >
          <Text fontWeight="bold" mb={1}>
            {t("planningAvailability.error.title")}
          </Text>
          <Text fontSize="sm">
            {(error as any)?.message ?? t("planningAvailability.error.fallbackMessage")}
          </Text>
        </Box>
      ) : slots.length === 0 ? (
        <Box border="1px solid var(--chakra-colors-border)" p={6} borderRadius="lg">
          {t("planningAvailability.emptyStates.noSlots")}
        </Box>
      ) : (
        <>
          <Grid templateColumns={`repeat(${cols}, minmax(0, 1fr))`} gap={3}>
            {visibleSlots.map((b, idx) => {
              const color =
                (b.estado === "valido" && "#10b981") ||
                (b.estado === "advertencia" && "#f59e0b") ||
                "#d1d5db"

              const estadoLabel =
                b.estado === "valido"
                  ? t("planningAvailability.legend.valid")
                  : b.estado === "advertencia"
                    ? t("planningAvailability.legend.warning")
                    : String(b.estado)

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
                      <Text fontWeight="bold" fontSize="md">
                        {b.hora_inicio}
                      </Text>
                      <Box w="10px" h="10px" borderRadius="full" bg={color} />
                    </Flex>
                    <Text fontSize="sm" color="fg.muted">
                      {t("planningAvailability.slot.range", {
                        end: b.hora_fin,
                        status: estadoLabel,
                      })}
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
                onClick={() => setVisibleCount((c) => Math.min(c + 10, slots.length))}
              >
                {t("planningAvailability.loadMore.label", {
                  count: Math.min(slots.length - visibleCount, 10),
                })}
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
              {t("planningAvailability.goToCalendar")}
            </Button>
          </Flex>
        </>
      )}
    </Container>
  )
}

export default PantallaDisponibilidad
