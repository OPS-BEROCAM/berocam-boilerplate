// src/routes/$dominio/planning/dashboard.tsx
import { useMemo, useState } from "react"
import { FiPlus, FiList, FiTrash2, FiEye, FiEyeOff, FiChevronDown, FiSearch } from "react-icons/fi"

import {
  Box,
  Button,
  Collapsible,
  Container,
  Flex,
  Grid,
  Heading,
  HStack,
  Spinner,
  Stat,
  Table,
  Text,
  Separator,
  Alert,
  Input,
  Icon,
  Popover,
} from "@chakra-ui/react"
import { createRoute, useNavigate, redirect } from "@tanstack/react-router"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { DominioLayoutRoute } from "../_layout"
import {
  ServiciosService,
  ZonasGeograficasService,
  type ServicioAsignadoRead,
  OpenAPI,
  type UserPublic,
} from "@/client"
import { Checkbox } from "@/components/ui/checkbox"
import { useDominio } from "@/hooks/useDominio"
import { useTranslation } from "react-i18next"
import {
  RouteTemplate,
  isRouteAllowedForRole,
  mapRawRole,
  getHomeRouteForRole,
} from "@/security/rolePermissions"

export const DominioPlanningDashboardRoute = createRoute({
  path: "/planning/dashboard",
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
    const qc = context.queryClient
    const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
    const role = mapRawRole(currentUser?.role_name)

    // Si aún no tenemos user/rol, no decidimos permisos aquí.
    if (!currentUser || !role) return

    if (!isRouteAllowedForRole(role, RouteTemplate.PLANNING_DASHBOARD)) {
      const to = getHomeRouteForRole(role)
      throw redirect({
        to,
        params: { dominio: params.dominio },
        replace: true,
      })
    }
  },
  component: PlanningDashboardPage,
})

const todayYYYYMMDD = () => new Date().toISOString().slice(0, 10)

// Colores asociados a los estados de confirmación (códigos del backend)
const confirmacionColors: Record<string, string> = {
  pendiente: "#fef3c7",
  confirmado: "#d1fae5",
  realizado: "#e0e7ff",
}

type KPI = {
  total: number
  pendiente: number
  confirmado: number
  realizado: number
  valido: number
  advertencia: number
  conflicto: number
}

// tipo local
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

type DashFilters = {
  fecha: string
  zonaIds: string[]
  tipoIds: string[]
}

function MultiSearchSelectFilter({
  label,
  placeholder,
  searchPlaceholder = "Buscar...",
  noResultsLabel = "Sin resultados",
  clearLabel = "Limpiar",
  doneLabel = "Hecho",
  options,
  value,
  onChange,
  minW = "220px",
}: {
  label: string
  placeholder?: string
  searchPlaceholder?: string
  noResultsLabel?: string
  clearLabel?: string
  doneLabel?: string
  options: { id: string; descripcion: string }[]
  value: string[]
  onChange: (vals: string[]) => void
  minW?: string | number
}) {
  const [query, setQuery] = useState("")

  const filtered = options.filter((o) =>
    o.descripcion.toLowerCase().includes(query.toLowerCase()),
  )

  const toggle = (id: string, next?: boolean) => {
    const has = value.includes(id)
    const shouldAdd = next !== undefined ? next : !has
    onChange(shouldAdd ? [...value, id] : value.filter((v) => v !== id))
  }

  const toBool = (next: unknown): boolean => {
    if (typeof next === "boolean") return next
    if (typeof next === "string") return next === "true"
    if (next && typeof next === "object" && "checked" in (next as any)) {
      return !!(next as any).checked
    }
    if (next === "indeterminate") return false
    return next === true
  }

  const firstLabel =
    value.length > 0
      ? options.find((o) => o.id === value[0])?.descripcion ?? value[0]
      : undefined
  const extra = Math.max(0, value.length - 1)

  return (
    <Box minW={minW} whiteSpace="normal">
      <Text mb={1} color="gray.600" fontSize="sm">
        {label}
      </Text>

      <Popover.Root>
        <Popover.Trigger>
          <Button variant="outline" size="sm" w="full">
            <HStack w="full" justify="space-between">
              <Text
                color={value.length === 0 ? "gray.500" : "inherit"}
                fontSize="sm"
                css={{
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                  display: "block",
                  maxW: "calc(100% - 18px)",
                }}
              >
                {value.length === 0
                  ? placeholder ?? "Selecciona..."
                  : extra > 0
                    ? `${firstLabel} +${extra}`
                    : firstLabel}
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
                  filtered.map((opt) => (
                    <HStack key={opt.id} py={1}>
                      <Checkbox
                        checked={value.includes(opt.id)}
                        onCheckedChange={(next) => toggle(opt.id, toBool(next))}
                      >
                        {opt.descripcion}
                      </Checkbox>
                    </HStack>
                  ))
                )}
              </Box>

              <HStack mt={3} justify="space-between">
                <Button size="xs" variant="ghost" onClick={() => onChange([])}>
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


// function FilterBar({
//   value,
//   onChange,
//   onSubmit,
//   onReset,
//   isOpen,
//   labels,
// }: {
//   value: DashFilters
//   onChange: (f: DashFilters) => void
//   onSubmit: () => void
//   onReset: () => void
//   isOpen: boolean
//   labels: {
//     date: string
//     zone: string
//     serviceType: string
//     allZones: string
//     allServices: string
//     search: string
//     reset: string
//     searchPlaceholder?: string
//   }
// }) {
//   const v = value || {}

//   return (
//     <Collapsible.Root open={isOpen}>
//       <Collapsible.Content>
//         {/* Desktop (lg+): una línea compacta */}
//         <Box
//           display={{ base: "none", lg: "block" }}
//           py={3}
//           overflowX="auto"
//           css={{ "&::-webkit-scrollbar": { height: "6px" } }}
//         >
//           <HStack align="end" gap={2} whiteSpace="nowrap" w="max-content">
//             <Box minW="180px" whiteSpace="normal">
//               <Text mb={1} color="gray.600" fontSize="sm">
//                 {labels.date}
//               </Text>
//               <Input
//                 type="date"
//                 value={v.fecha}
//                 onChange={(e) => onChange({ ...v, fecha: e.target.value })}
//                 size="sm"
//                 borderColor="gray.300"
//               />
//             </Box>

//             {/* estos options los pasas desde la página (ver abajo) */}
//             {/* aquí solo pintamos “slots” para que el layout sea idéntico */}
//             <Box display="contents">{/* injected from parent via composition */}</Box>

//             <HStack gap={2} align="center" justify="flex-end">
//               <Button size="sm" variant="solid" onClick={onSubmit}>
//                 {labels.search}
//               </Button>
//               <Button size="sm" variant="ghost" onClick={onReset}>
//                 {labels.reset}
//               </Button>
//             </HStack>
//           </HStack>
//         </Box>

//         {/* Móvil/Tablet */}
//         <Box display={{ base: "block", lg: "none" }} py={3}>
//           <Box
//             display="grid"
//             gridTemplateColumns={{ base: "1fr", sm: "1fr 1fr" }}
//             gap={3}
//             alignItems="end"
//           >
//             <Box>
//               <Text mb={1} color="gray.600" fontSize="sm">
//                 {labels.date}
//               </Text>
//               <Input
//                 type="date"
//                 value={v.fecha}
//                 onChange={(e) => onChange({ ...v, fecha: e.target.value })}
//                 size="sm"
//                 borderColor="gray.300"
//               />
//             </Box>

//             <Box display="contents">{/* injected */}</Box>

//             <HStack gap={3} align="center" justify="flex-start">
//               <Button size="sm" variant="solid" onClick={onSubmit}>
//                 {labels.search}
//               </Button>
//               <Button size="sm" variant="ghost" onClick={onReset}>
//                 {labels.reset}
//               </Button>
//             </HStack>
//           </Box>

//           <Box w="full" borderTopWidth="1px" borderColor="gray.200" mt={3} />
//         </Box>
//       </Collapsible.Content>
//     </Collapsible.Root>
//   )
// }

function PlanningDashboardPage() {
  const navigate = useNavigate()
  const dominio = useDominio()
  const { t } = useTranslation("$dominio")

  const HOY = useMemo(() => todayYYYYMMDD(), [])
  const [filtersOpen, setFiltersOpen] = useState(true)

  const baseFilters: DashFilters = useMemo(
    () => ({ fecha: HOY, zonaIds: [], tipoIds: [] }),
    [HOY],
  )

  const [fDraft, setFDraft] = useState<DashFilters>(baseFilters)
  const [fApplied, setFApplied] = useState<DashFilters>(baseFilters)

  const applyFilters = () => setFApplied(fDraft)
  const resetFilters = () => {
    setFDraft(baseFilters)
    setFApplied(baseFilters)
  }


  const base = (OpenAPI as any)?.BASE || ""
  const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"

  // Catálogos
  const { data: zonas } = useQuery({
    queryKey: ["zonas"],
    queryFn: () => ZonasGeograficasService.zonasGeograficasListarZonas(),
    staleTime: 5 * 60_000,
  })

  const { data: servicios } = useQuery({
    queryKey: ["servicios"],
    queryFn: () => ServiciosService.serviciosListarServicios(),
    staleTime: 5 * 60_000,
  })

  // ✅ Asignaciones SOLO del día/filtros (server-side)
  const {
    data: asignaciones = [],
    isLoading,
    error,
    isPlaceholderData,
  } = useQuery<ServicioAsignadoRead[], Error>({
    queryKey: ["asignaciones-dashboard", fApplied.fecha, fApplied.zonaIds, fApplied.tipoIds],
    enabled: !!fApplied.fecha,
    queryFn: async () => {
      const params = new URLSearchParams()
      params.set("fecha", fApplied.fecha)

      for (const zid of fApplied.zonaIds) params.append("zona_id", zid)
      for (const tid of fApplied.tipoIds) params.append("tipo_servicio_id", tid)

      const url = `${String(base).replace(/\/$/, "")}/asignaciones/?${params.toString()}`
      const resp = await fetch(url, { credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      return (await resp.json()) as ServicioAsignadoRead[]
    },
    staleTime: 30_000,
    placeholderData: keepPreviousData,
  })

  // Festivos de la zona seleccionada (incluye zona_id = null desde el backend)
  const { data: festivosZona } = useQuery({
    queryKey: ["festivos-zona", fApplied.zonaIds],
    queryFn: async () => {
      if (fApplied.zonaIds.length === 0) return []
      const url = `${String(base).replace(/\/$/, "")}/festivos/?zona_id=${fApplied.zonaIds}`
      const resp = await fetch(url, { credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      return (await resp.json()) as Festivo[]
    },
    enabled: fApplied.zonaIds.length > 0,
    staleTime: 60_000,
  })

  // Helpers de nombre
  const zonaName = useMemo(() => {
    const m = new Map<string, string>()
      ; (zonas ?? []).forEach((z: any) => m.set(String(z.id), z.nombre))
    return (id?: string) => (id ? m.get(String(id)) ?? String(id).slice(0, 8) : "")
  }, [zonas])

  const servicioName = useMemo(() => {
    const m = new Map<string, string>()
      ; (servicios ?? []).forEach((s: any) => m.set(String(s.id), s.nombre))
    return (id?: string) => (id ? m.get(String(id)) ?? String(id).slice(0, 8) : "")
  }, [servicios])

  // Zona seleccionada (objeto)
  const zonaActual = useMemo(() => {
    if (fApplied.zonaIds.length !== 1) return null
    return (zonas ?? []).find((z: any) => String(z.id) === fApplied.zonaIds[0]) ?? null
  }, [zonas, fApplied.zonaIds])

  const esDiaFestivoSeleccionado = useMemo(() => {
    if (!fApplied.fecha || !festivosZona) return false
    const d = new Date(`${fApplied.fecha}T00:00:00`)
    const day = d.getDate()
    const month = d.getMonth() + 1

    return festivosZona.some((f) => {
      if (f.recurrente) return Number(f.dia) === day && Number(f.mes) === month
      return f.fecha === fApplied.fecha
    })
  }, [fApplied.fecha, festivosZona])

  const isZonaCerrada = useMemo(() => {
    if (!zonaActual || fApplied.zonaIds.length == 0 || !fApplied.fecha) return false
    const d = new Date(`${fApplied.fecha}T00:00:00`)
    const dow = d.getDay() // 0=domingo ... 6=sábado
    const sabadoHabil = (zonaActual as any)?.sabado_habil ?? false
    const domingoHabil = (zonaActual as any)?.domingo_habil ?? false
    const festivoHabil = (zonaActual as any)?.festivo_habil ?? false

    if (dow === 6 && !sabadoHabil) return true
    if (dow === 0 && !domingoHabil) return true
    if (esDiaFestivoSeleccionado && !festivoHabil) return true

    return false
  }, [zonaActual, fApplied.zonaIds, fApplied.fecha, esDiaFestivoSeleccionado])

  // Ya viene filtrado del servidor; aquí solo ordenamos por hora.
  const asignacionesFiltradas = useMemo(() => {
    const list = (asignaciones ?? []) as ServicioAsignadoRead[]
    return [...list].sort((a, b) =>
      String(a.hora_inicio).localeCompare(String(b.hora_inicio)),
    )
  }, [asignaciones])

  // KPIs
  const kpi: KPI = useMemo(() => {
    const k: KPI = {
      total: 0,
      pendiente: 0,
      confirmado: 0,
      realizado: 0,
      valido: 0,
      advertencia: 0,
      conflicto: 0,
    }
    asignacionesFiltradas.forEach((a) => {
      k.total += 1
      if (a.estado_confirmacion === "pendiente") k.pendiente += 1
      if (a.estado_confirmacion === "confirmado") k.confirmado += 1
      if (a.estado_confirmacion === "realizado") k.realizado += 1
      if ((a as any).estado_validacion === "valido") k.valido += 1
      if ((a as any).estado_validacion === "advertencia") k.advertencia += 1
      if ((a as any).estado_validacion === "conflicto") k.conflicto += 1
    })
    return k
  }, [asignacionesFiltradas])

  const resumenPorZona = useMemo(() => {
    const map = new Map<string, any>()
    asignacionesFiltradas.forEach((a) => {
      const key = String(a.zona_id)
      if (!map.has(key)) {
        map.set(key, {
          zonaLabel: zonaName(key),
          total: 0,
          pendiente: 0,
          confirmado: 0,
          realizado: 0,
          valido: 0,
          advertencia: 0,
          conflicto: 0,
        })
      }
      const z = map.get(key)!
      z.total += 1
      if (a.estado_confirmacion === "pendiente") z.pendiente += 1
      if (a.estado_confirmacion === "confirmado") z.confirmado += 1
      if (a.estado_confirmacion === "realizado") z.realizado += 1
      if ((a as any).estado_validacion === "valido") z.valido += 1
      if ((a as any).estado_validacion === "advertencia") z.advertencia += 1
      if ((a as any).estado_validacion === "conflicto") z.conflicto += 1
    })
    const arr = Array.from(map.values())
    arr.sort((a, b) => a.zonaLabel.localeCompare(b.zonaLabel))
    return arr
  }, [asignacionesFiltradas, zonaName])

  return (
    <Container maxW="full" pb={6}>
      <Heading size="lg" mb={1}>
        {t("planningDashboard.title")}
      </Heading>

      {/* Filtros + CTAs */}
      <Box mb={4} borderWidth="1px" borderRadius="lg" bg="white">
        <Box p={3}>
          <HStack w="full" align="center">
            <Text color="fg.muted">
              {t("planningDashboard.summaryFor", { date: fApplied.fecha })}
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
                    ? t("planningDashboard.filters.hide")
                    : t("planningDashboard.filters.show")}
                </span>
              </HStack>
            </Button>
          </HStack>

          {/* Opciones para los selects buscables */}
          {/** all + catálogo */}
          {/** zona */}
          {/** tipo */}
          {(() => {
            const zoneOptions = (zonas ?? []).map((z: any) => ({
              id: String(z.id),
              descripcion: z.nombre,
            }))
            const serviceOptions = (servicios ?? []).map((s: any) => ({
              id: String(s.id),
              descripcion: s.nombre,
            }))


            const commonSelect = {
              searchPlaceholder: "Buscar...",
              noResultsLabel: "Sin resultados",
              clearLabel: "Limpiar",
              doneLabel: "Hecho",
            }

            return (
              <>
                <Collapsible.Root open={filtersOpen}>
                  <Collapsible.Content>
                    {/* Desktop */}
                    <Box
                      display={{ base: "none", lg: "block" }}
                      py={3}
                      overflowX="auto"
                      css={{ "&::-webkit-scrollbar": { height: "6px" } }}
                    >
                      <HStack align="end" gap={2} whiteSpace="nowrap" w="max-content">
                        <Box minW="180px" whiteSpace="normal">
                          <Text mb={1} color="gray.600" fontSize="sm">
                            {t("planningDashboard.filters.date")}
                          </Text>
                          <Input
                            type="date"
                            value={fDraft.fecha}
                            onChange={(e) => setFDraft({ ...fDraft, fecha: e.target.value })}
                            size="sm"
                            borderColor="gray.300"
                          />
                        </Box>

                        <MultiSearchSelectFilter
                          label={t("planningDashboard.filters.zone")}
                          placeholder={t("planningDashboard.filters.allZones")}
                          options={zoneOptions}
                          value={fDraft.zonaIds}
                          onChange={(vals) => setFDraft({ ...fDraft, zonaIds: vals })}
                          minW="240px"
                        />

                        <MultiSearchSelectFilter
                          label={t("planningDashboard.filters.serviceType")}
                          placeholder={t("planningDashboard.filters.allServices")}
                          options={serviceOptions}
                          value={fDraft.tipoIds}
                          onChange={(vals) => setFDraft({ ...fDraft, tipoIds: vals })}
                          minW="260px"
                        />

                        <HStack gap={2} align="center" justify="flex-end">
                          <Button
                            size="sm"
                            variant="solid"
                            onClick={() => {
                              applyFilters()
                            }}
                          >
                            {t("helpRequests.filters.actions.search")}
                          </Button>
                          <Button
                            variant="subtle"
                            onClick={resetFilters}
                            gap={1}
                            justifySelf={{ base: "start", md: "end" }}
                          >
                            <FiTrash2 />
                            {t("planningDashboard.buttons.clearFilters")}
                          </Button>

                        </HStack>
                      </HStack>
                    </Box>

                    {/* Mobile/Tablet */}
                    <Box display={{ base: "block", lg: "none" }} py={3}>
                      <Box
                        display="grid"
                        gridTemplateColumns={{ base: "1fr", sm: "1fr 1fr" }}
                        gap={3}
                        alignItems="end"
                      >
                        <Box>
                          <Text mb={1} color="gray.600" fontSize="sm">
                            {t("planningDashboard.filters.date")}
                          </Text>
                          <Input
                            type="date"
                            value={fDraft.fecha}
                            onChange={(e) => setFDraft({ ...fDraft, fecha: e.target.value })}
                            size="sm"
                            borderColor="gray.300"
                          />
                        </Box>

                        <MultiSearchSelectFilter
                          label={t("planningDashboard.filters.zone")}
                          placeholder={t("planningDashboard.filters.allZones")}
                          options={zoneOptions}
                          value={fDraft.zonaIds}
                          onChange={(val) => setFDraft({ ...fDraft, zonaIds: val })}
                          minW="unset"
                          {...commonSelect}
                        />

                        <MultiSearchSelectFilter
                          label={t("planningDashboard.filters.serviceType")}
                          placeholder={t("planningDashboard.filters.allServices")}
                          options={serviceOptions}
                          value={fDraft.tipoIds}
                          onChange={(val) => setFDraft({ ...fDraft, tipoIds: val })}
                          minW="unset"
                          {...commonSelect}
                        />

                        <HStack gap={3} align="center" justify="flex-start">
                          <Button
                            size="sm"
                            variant="solid"
                            onClick={() => {
                              applyFilters()
                            }}
                          >
                            {t("helpRequests.filters.actions.search")}
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => {
                              resetFilters()
                            }}
                          >
                            {t("helpRequests.filters.actions.reset")}
                          </Button>
                        </HStack>
                      </Box>

                      <Box w="full" borderTopWidth="1px" borderColor="gray.200" mt={3} />
                    </Box>
                  </Collapsible.Content>
                </Collapsible.Root>

                {/* CTAs abajo (como tu versión, sin tocar) */}
                <HStack gap={2} wrap="wrap" mt={3}>
                  <Button
                    onClick={() =>
                      navigate({
                        to: "/$dominio/planning/orders/new",
                        params: { dominio: dominio! },
                        search: {
                          zonaId: "",
                          servicioId: "",
                          opcionId: "",
                          fecha: "",
                          hora: "",
                        },
                      })
                    }
                    gap={1}
                  >
                    <FiPlus />
                    {t("planningDashboard.buttons.createOrder")}
                  </Button>

                  <Button
                    variant="subtle"
                    onClick={() =>
                      navigate({
                        to: "/$dominio/planning/orders",
                        params: { dominio: dominio! },
                        search: { page: 1 },
                      })
                    }
                    gap={1}
                  >
                    <FiList />
                    {t("planningDashboard.buttons.viewOrders")}
                  </Button>
                </HStack>
              </>
            )
          })()}
        </Box>
      </Box>


      {
        error ? (
          <Alert.Root status="error" mb={4}>
            <Alert.Indicator />
            <Alert.Description>
              {t("planningDashboard.error.loading")}
            </Alert.Description>
          </Alert.Root>
        ) : null
      }

      {
        isLoading ? (
          <Flex justify="center" py={10}>
            <Spinner size="lg" />
          </Flex>
        ) : (
          <>
            {/* KPIs */}
            <Grid
              templateColumns={{
                base: "repeat(1, 1fr)",
                sm: "repeat(2, 1fr)",
                md: "repeat(3, 1fr)",
                lg: "repeat(4, 1fr)",
                xl: "repeat(7, 1fr)",
              }}
              gap={4}
              mb={4}
              opacity={isPlaceholderData ? 0.6 : 1}
            >
              <Stat.Root
                border="1px solid var(--chakra-colors-border)"
                p={3}
                borderRadius="lg"
                bg="white"
              >
                <Stat.Label>{t("planningDashboard.kpi.total")}</Stat.Label>
                <Stat.ValueText>{kpi.total}</Stat.ValueText>
                <Stat.HelpText>{t("planningDashboard.kpi.assignments")}</Stat.HelpText>
              </Stat.Root>

              <Stat.Root
                border="1px solid var(--chakra-colors-border)"
                p={3}
                borderRadius="lg"
                bg={confirmacionColors.pendiente}
              >
                <Stat.Label>{t("planningDashboard.kpi.pending")}</Stat.Label>
                <Stat.ValueText>
                  {kpi.pendiente} (
                  {kpi.total ? Math.round((kpi.pendiente / kpi.total) * 100) : 0}
                  %)
                </Stat.ValueText>
                <Stat.HelpText>{t("planningDashboard.kpi.status")}</Stat.HelpText>
              </Stat.Root>

              <Stat.Root
                border="1px solid var(--chakra-colors-border)"
                p={3}
                borderRadius="lg"
                bg={confirmacionColors.confirmado}
              >
                <Stat.Label>{t("planningDashboard.kpi.confirmed")}</Stat.Label>
                <Stat.ValueText>
                  {kpi.confirmado} (
                  {kpi.total ? Math.round((kpi.confirmado / kpi.total) * 100) : 0}
                  %)
                </Stat.ValueText>
                <Stat.HelpText>{t("planningDashboard.kpi.status")}</Stat.HelpText>
              </Stat.Root>

              <Stat.Root
                border="1px solid var(--chakra-colors-border)"
                p={3}
                borderRadius="lg"
                bg={confirmacionColors.realizado}
              >
                <Stat.Label>{t("planningDashboard.kpi.done")}</Stat.Label>
                <Stat.ValueText>
                  {kpi.realizado} (
                  {kpi.total ? Math.round((kpi.realizado / kpi.total) * 100) : 0}
                  %)
                </Stat.ValueText>
                <Stat.HelpText>{t("planningDashboard.kpi.status")}</Stat.HelpText>
              </Stat.Root>
            </Grid>

            {/* Asignaciones del día */}
            <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden">
              <Box px={4} py={3} borderBottomWidth="1px">
                <Heading size="md">
                  {t("planningDashboard.table.dayAssignmentsTitle")}
                </Heading>
              </Box>
              <Box p={4} opacity={isPlaceholderData ? 0.6 : 1}>
                <Table.Root>
                  <Table.Header>
                    <Table.Row>
                      <Table.ColumnHeader>
                        {t("planningDashboard.table.columns.service")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader>
                        {t("planningDashboard.table.columns.zone")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader>
                        {t("planningDashboard.table.columns.time")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader>
                        {t("planningDashboard.table.columns.status")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader>
                        {t("planningDashboard.table.columns.order")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader textAlign="center">
                        {t("planningDashboard.table.columns.actions")}
                      </Table.ColumnHeader>
                    </Table.Row>
                  </Table.Header>

                  <Table.Body>
                    {asignacionesFiltradas.map((a) => (
                      <Table.Row key={a.id}>
                        <Table.Cell>
                          {servicioName(String(a.tipo_servicio_id))}
                        </Table.Cell>
                        <Table.Cell>{zonaName(String(a.zona_id))}</Table.Cell>
                        <Table.Cell>{String(a.hora_inicio).slice(0, 5)}</Table.Cell>
                        <Table.Cell>
                          <Box
                            px={2}
                            py={1}
                            bg={
                              confirmacionColors[a.estado_confirmacion ?? ""] ??
                              "gray.100"
                            }
                            border="1px solid"
                            borderColor="gray.300"
                            borderRadius="md"
                            boxShadow="xs"
                            fontSize="xs"
                            fontWeight="semibold"
                            display="inline-block"
                            minW="84px"
                            textAlign="center"
                          >
                            {a.estado_confirmacion
                              ? t(`planningDashboard.status.${a.estado_confirmacion}`)
                              : ""}
                          </Box>
                        </Table.Cell>
                        <Table.Cell>
                          {!!(a as any).orden_codigo
                            ? String((a as any).orden_codigo)
                            : "-"}
                        </Table.Cell>
                        <Table.Cell>
                          <HStack gap={2} justify="center">
                            {!!(a as any).orden_id && (
                              <Button
                                size="xs"
                                onClick={() =>
                                  navigate({
                                    to: "/$dominio/planning/orders/$id",
                                    params: {
                                      dominio: dominio!,
                                      id: String((a as any).orden_id),
                                    },
                                  })
                                }
                                gap={2}
                              >
                                <FiEye />
                                {t("planningDashboard.buttons.viewOrder")}
                              </Button>
                            )}
                          </HStack>
                        </Table.Cell>
                      </Table.Row>
                    ))}
                  </Table.Body>
                </Table.Root>

                {asignacionesFiltradas.length === 0 &&
                  fApplied.zonaIds.length === 1 &&
                  isZonaCerrada && (
                    <Box
                      p={4}
                      border="1px solid var(--chakra-colors-yellow-200)"
                      bg="yellow.50"
                      borderRadius="lg"
                      mt={3}
                    >
                      <Text fontWeight="semibold">
                        {t("planningDashboard.table.noAssignmentsClosedZoneTitle", {
                          zone: zonaName(fApplied.zonaIds[0]),
                          date: fApplied.fecha,
                        })}
                      </Text>
                      <Text fontSize="sm" color="gray.700">
                        {t("planningDashboard.table.noAssignmentsClosedZoneDescription")}
                      </Text>
                    </Box>
                  )}

                {asignacionesFiltradas.length === 0 &&
                  !(fApplied.zonaIds.length !== 0 && isZonaCerrada) && (
                    <Box p={4}>
                      <Text color="gray.600">
                        {t("planningDashboard.table.noAssignments")}
                      </Text>
                    </Box>
                  )}
              </Box>
            </Box>

            {/* Resumen por zona */}
            <Box
              borderWidth="1px"
              borderRadius="lg"
              bg="white"
              overflow="hidden"
              mb={6}
            >
              <Box px={4} py={3} borderBottomWidth="1px">
                <Heading size="md">
                  {t("planningDashboard.summaryByZone.title", { date: fApplied.fecha })}
                </Heading>
              </Box>
              <Box p={4} opacity={isPlaceholderData ? 0.6 : 1}>
                <Table.Root>
                  <Table.Header>
                    <Table.Row>
                      <Table.ColumnHeader>
                        {t("planningDashboard.summaryByZone.columns.zone")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader textAlign="right">
                        {t("planningDashboard.summaryByZone.columns.total")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader textAlign="right">
                        {t("planningDashboard.summaryByZone.columns.pending")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader textAlign="right">
                        {t("planningDashboard.summaryByZone.columns.confirmed")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader textAlign="right">
                        {t("planningDashboard.summaryByZone.columns.done")}
                      </Table.ColumnHeader>
                    </Table.Row>
                  </Table.Header>
                  <Table.Body>
                    {resumenPorZona.map((z: any) => (
                      <Table.Row key={z.zonaLabel}>
                        <Table.Cell>
                          <Text fontWeight="semibold">{z.zonaLabel}</Text>
                        </Table.Cell>
                        <Table.Cell textAlign="right">{z.total}</Table.Cell>
                        <Table.Cell textAlign="right">{z.pendiente}</Table.Cell>
                        <Table.Cell textAlign="right">{z.confirmado}</Table.Cell>
                        <Table.Cell textAlign="right">{z.realizado}</Table.Cell>
                      </Table.Row>
                    ))}
                  </Table.Body>
                </Table.Root>

                {resumenPorZona.length === 0 && (
                  <Box p={4}>
                    <Text color="gray.600">
                      {t("planningDashboard.summaryByZone.noData")}
                    </Text>
                  </Box>
                )}
              </Box>
            </Box>

            <Separator my={6} visibility="hidden" />
          </>
        )
      }
    </Container >
  )
}

export default PlanningDashboardPage
