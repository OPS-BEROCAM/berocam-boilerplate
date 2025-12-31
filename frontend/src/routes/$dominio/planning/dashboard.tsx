// src/routes/$dominio/planning/dashboard.tsx
import { useMemo, useState } from "react"
import { FiTrash2, FiEye, FiEyeOff, FiChevronDown, FiSearch } from "react-icons/fi"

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
  Tag,
  Text,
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
  OrdenServicioService,
  AsignacionesService,
  type OrdenServicioRead,
  RecursosService,
  type RecursoRead,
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

const dashboardCardColors: Record<string, string> = {
  pending: confirmacionColors.pendiente,
  withTeam: "#d1fae5",
  withoutTeam: "#fee2e2",
  done: confirmacionColors.realizado,
  new: "#e0f2fe",
  cancelled: "#fee2e2",
}

type CardFilter =
  | "pending"
  | "withTeam"
  | "withoutTeam"
  | "done"
  | "new"
  | "cancelled"
  | null

type SortDirection = "asc" | "desc"

type OrderSortKey =
  | "codigo"
  | "responsableNombre"
  | "fechaCreacion"
  | "servicios"
  | "zonas"
  | "servicioFechas"
  | "estado"

type OrderSortState = {
  key: OrderSortKey
  direction: SortDirection
}

type OrderRow = {
  id: string
  responsableNombre: string
  codigo: string
  estadoOrden?: string | null
  estadoConfirmacion?: string | null
  fechaCreacion?: string | null
  servicioFechas: string[]
  servicios: string[]
  zonas: string[]
  horas: string[]
  hasEquipo: boolean
  hasAssignments: boolean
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
  const [cardFilter, setCardFilter] = useState<CardFilter>(null)
  const [orderSort, setOrderSort] = useState<OrderSortState | null>(null)

  const clampFecha = (value: string) => (value && value < HOY ? HOY : value)

  const baseFilters: DashFilters = useMemo(
    () => ({ fecha: HOY, zonaIds: [], tipoIds: [] }),
    [HOY],
  )

  const [fDraft, setFDraft] = useState<DashFilters>(baseFilters)
  const [fApplied, setFApplied] = useState<DashFilters>(baseFilters)

  const applyFilters = () => {
    const safeFecha = clampFecha(fDraft.fecha)
    const next = { ...fDraft, fecha: safeFecha }
    setFDraft(next)
    setFApplied(next)
  }
  const resetFilters = () => {
    setFDraft(baseFilters)
    setFApplied(baseFilters)
    setCardFilter(null)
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

  const { data: recursos } = useQuery({
    queryKey: ["recursos"],
    queryFn: () => RecursosService.recursosListarRecursos(),
    staleTime: 5 * 60_000,
  })

  // ✅ Asignaciones SOLO del día/filtros (server-side)
  const {
    data: asignaciones = [],
    isLoading: asignacionesLoading,
    error: asignacionesError,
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

  const {
    data: ordenes = [],
    isLoading: ordenesLoading,
    error: ordenesError,
  } = useQuery<OrdenServicioRead[], Error>({
    queryKey: ["ordenes-dashboard"],
    queryFn: () => OrdenServicioService.ordenServicioListarOrdenesServicio(),
    staleTime: 60_000,
  })

  const isLoading = asignacionesLoading || ordenesLoading
  const hasError = Boolean(asignacionesError || ordenesError)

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

  const recursoName = useMemo(() => {
    const m = new Map<string, string>()
      ; (recursos ?? []).forEach((r: RecursoRead) => m.set(String(r.id), r.nombre))
    return (id?: string | null) => (id ? m.get(String(id)) ?? String(id) : "-")
  }, [recursos])

  const ordersById = useMemo(() => {
    const m = new Map<string, OrdenServicioRead>()
      ; (ordenes ?? []).forEach((o) => m.set(String(o.id), o))
    return m
  }, [ordenes])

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

  const assignmentsByOrder = useMemo(() => {
    const map = new Map<string, ServicioAsignadoRead[]>()
    asignacionesFiltradas.forEach((a) => {
      const orderId = (a as any).orden_id ? String((a as any).orden_id) : ""
      if (!orderId) return
      const list = map.get(orderId)
      if (list) list.push(a)
      else map.set(orderId, [a])
    })
    return map
  }, [asignacionesFiltradas])

  const orderRowsBase = useMemo(() => {
    const rows: OrderRow[] = []
    const statusRank: Record<string, number> = {
      pendiente: 0,
      confirmado: 1,
      realizado: 2,
    }

    assignmentsByOrder.forEach((items, orderId) => {
      const order = ordersById.get(orderId)
      const servicioIds = new Set<string>()
      const zonaLabels = new Set<string>()
      const horaLabels = new Set<string>()
      const fechaLabels = new Set<string>()
      let estadoConfirmacion: string | null = null
      let estadoRank = Number.POSITIVE_INFINITY
      const hasEquipo = Boolean(order?.responsable_recurso_id)

      items.forEach((a) => {
        if (a.tipo_servicio_id) servicioIds.add(String(a.tipo_servicio_id))
        if (a.zona_id) zonaLabels.add(zonaName(String(a.zona_id)))
        const fecha = String((a as any).fecha ?? "").slice(0, 10)
        const hora = String(a.hora_inicio ?? "").slice(0, 5)
        const fechaHora = fecha
          ? hora
            ? `${fecha} - ${hora}`
            : fecha
          : ""
        if (fechaHora) fechaLabels.add(fechaHora)
        if (hora) horaLabels.add(hora)

        const estado = a.estado_confirmacion
        if (estado && statusRank[estado] !== undefined && statusRank[estado] < estadoRank) {
          estadoRank = statusRank[estado]
          estadoConfirmacion = estado
        }

      })

      const servicios = Array.from(servicioIds)
        .map((id) => servicioName(id))
        .filter((label) => label)
      const zonas = Array.from(zonaLabels).filter((label) => label)
      const servicioFechas = Array.from(fechaLabels).sort((a, b) => a.localeCompare(b))
      const horas = Array.from(horaLabels).sort((a, b) => a.localeCompare(b))
      const codigo = order?.codigo ? String(order.codigo) : String(orderId).slice(0, 8)
  const responsableNombre = recursoName(order?.responsable_recurso_id)

  rows.push({
    id: orderId,
    responsableNombre,
        codigo,
        estadoOrden: order?.estado ?? null,
        estadoConfirmacion,
        fechaCreacion: order?.fecha_creacion ?? null,
        servicioFechas,
        servicios,
        zonas,
        horas,
        hasEquipo,
        hasAssignments: true,
      })
    })

    rows.sort((a, b) => {
      const ha = a.horas[0] ?? "99:99"
      const hb = b.horas[0] ?? "99:99"
      return ha.localeCompare(hb)
    })

    return rows
  }, [assignmentsByOrder, ordersById, recursoName, servicioName, zonaName])

  const orderIdsFromAssignments = useMemo(
    () => new Set(assignmentsByOrder.keys()),
    [assignmentsByOrder],
  )

  const newOrdersFiltered = useMemo(() => {
    const date = fApplied.fecha
    if (!date) return []
    const list = (ordenes ?? []) as OrdenServicioRead[]
    return list.filter((o) => {
      const created = String(o.fecha_creacion ?? "").slice(0, 10)
      if (created !== date) return false

      if (fApplied.zonaIds.length > 0 && !orderIdsFromAssignments.has(String(o.id))) {
        return false
      }

      if (fApplied.tipoIds.length > 0) {
        const ids = (o.detalles ?? []).map((d) => String(d.servicio_id))
        if (!ids.some((id) => fApplied.tipoIds.includes(id))) return false
      }

      return true
    })
  }, [ordenes, fApplied.fecha, fApplied.tipoIds, fApplied.zonaIds, orderIdsFromAssignments])

  const newOrdersWithoutAssignments = useMemo(
    () => newOrdersFiltered.filter((o) => !orderIdsFromAssignments.has(String(o.id))),
    [newOrdersFiltered, orderIdsFromAssignments],
  )

  const newOrderIds = useMemo(
    () => newOrdersWithoutAssignments.map((o) => String(o.id)),
    [newOrdersWithoutAssignments],
  )

  const { data: asignacionesByNewOrden = {} } = useQuery<
    Record<string, ServicioAsignadoRead[]>
  >({
    queryKey: ["asignaciones-nuevas-dashboard", newOrderIds],
    enabled: newOrderIds.length > 0,
    queryFn: async () => {
      const entries = await Promise.all(
        newOrderIds.map(async (id) => {
          const asignaciones = await AsignacionesService.asignacionesListarPorOrden(id)
          return [id, asignaciones ?? []] as const
        }),
      )
      return Object.fromEntries(entries)
    },
    staleTime: 30_000,
  })

  const newOrderRows = useMemo(() => {
    return newOrdersWithoutAssignments.map((order) => {
        const extraAssignments = asignacionesByNewOrden[String(order.id)] ?? []
        const fechaLabels = new Set<string>()
        const horaLabels = new Set<string>()
        const zonaLabels = new Set<string>()
        extraAssignments.forEach((a) => {
          const fecha = String((a as any).fecha ?? "").slice(0, 10)
          const hora = String(a.hora_inicio ?? "").slice(0, 5)
          const fechaHora = fecha ? (hora ? `${fecha} - ${hora}` : fecha) : ""
          if (fechaHora) fechaLabels.add(fechaHora)
          if (hora) horaLabels.add(hora)
          if (a.zona_id) zonaLabels.add(zonaName(String(a.zona_id)))
        })
        const servicioFechas = Array.from(fechaLabels).sort((a, b) => a.localeCompare(b))
        const horas = Array.from(horaLabels).sort((a, b) => a.localeCompare(b))
        if (zonaLabels.size === 0 && order.direccion?.zona_asignada) {
          zonaLabels.add(zonaName(String(order.direccion.zona_asignada)))
        }
        const zonas = Array.from(zonaLabels).filter((label) => label)
        return {
          id: String(order.id),
          responsableNombre: recursoName(order.responsable_recurso_id),
          codigo: order.codigo ? String(order.codigo) : String(order.id).slice(0, 8),
          estadoOrden: order.estado ?? null,
          estadoConfirmacion: null,
          fechaCreacion: order.fecha_creacion ?? null,
          servicioFechas,
          servicios: (order.detalles ?? [])
            .map((d) => servicioName(String(d.servicio_id)))
            .filter((label) => label),
          zonas,
          horas,
          hasEquipo: Boolean(order.responsable_recurso_id),
          hasAssignments: extraAssignments.length > 0,
        }
      })
  }, [
    asignacionesByNewOrden,
    newOrdersWithoutAssignments,
    servicioName,
    recursoName,
    zonaName,
  ])

  const orderRowsAll = useMemo(() => {
    const map = new Map<string, OrderRow>()
    orderRowsBase.forEach((row) => {
      map.set(row.id, row)
    })
    newOrderRows.forEach((row) => {
      if (!map.has(row.id)) map.set(row.id, row)
    })
    return Array.from(map.values())
  }, [orderRowsBase, newOrderRows])

  const resolveRowIndicatorKeyBase = (
    row: OrderRow,
  ): Exclude<CardFilter, null> | null => {
    if (row.estadoOrden === "cancelada") return "cancelled"
    if (row.estadoConfirmacion === "realizado") return "done"
    if (row.estadoConfirmacion === "pendiente") return "pending"
    if (row.estadoConfirmacion === "confirmado") {
      return row.hasEquipo ? "withTeam" : "withoutTeam"
    }
    const created = row.fechaCreacion ? String(row.fechaCreacion).slice(0, 10) : ""
    if (created && created === fApplied.fecha) return "new"
    return null
  }

  const metrics = useMemo(() => {
    const counts = {
      pending: 0,
      withTeam: 0,
      withoutTeam: 0,
      done: 0,
      new: 0,
      cancelled: 0,
    }

    orderRowsAll.forEach((row) => {
      const key = resolveRowIndicatorKeyBase(row)
      if (key) counts[key] += 1
    })

    const confirmadasTotal = counts.withTeam + counts.withoutTeam + counts.done
    const totalPlanificadas =
      counts.pending + counts.withTeam + counts.withoutTeam + counts.done + counts.cancelled

    return {
      total: totalPlanificadas,
      pendientes: counts.pending,
      confirmadasTotal,
      ejecutadas: counts.done,
      conEquipo: counts.withTeam,
      sinEquipo: counts.withoutTeam,
      nuevas: counts.new,
      canceladas: counts.cancelled,
    }
  }, [orderRowsAll, fApplied.fecha])

  const orderRowsVisible = useMemo(() => {
    if (!cardFilter) return orderRowsAll

    return orderRowsAll.filter((row) => {
      const estado = row.estadoConfirmacion
      const isConfirmada = estado === "confirmado" || estado === "realizado"
      const created = row.fechaCreacion ? String(row.fechaCreacion).slice(0, 10) : ""

      switch (cardFilter) {
        case "pending":
          return estado === "pendiente"
        case "withTeam":
          return isConfirmada && row.hasEquipo
        case "withoutTeam":
          return isConfirmada && !row.hasEquipo
        case "done":
          return estado === "realizado"
        case "new":
          return Boolean(created) && created === fApplied.fecha
        case "cancelled":
          return row.estadoOrden === "cancelada"
        default:
          return true
      }
    })
  }, [cardFilter, orderRowsAll, fApplied.fecha])

  const orderRowsSorted = useMemo(() => {
    if (!orderSort) return orderRowsVisible

    const key = orderSort.key
    const direction = orderSort.direction === "asc" ? 1 : -1

    const getSortValue = (row: OrderRow) => {
      switch (key) {
        case "codigo":
          return row.codigo ?? ""
        case "responsableNombre":
          return row.responsableNombre ?? ""
        case "fechaCreacion":
          return row.fechaCreacion ? String(row.fechaCreacion) : ""
        case "servicios":
          return [...row.servicios].sort((a, b) => a.localeCompare(b)).join(" | ")
        case "zonas":
          return [...row.zonas].sort((a, b) => a.localeCompare(b)).join(" | ")
        case "servicioFechas":
          return row.servicioFechas[0] ?? ""
        case "estado": {
          const indicatorKey = resolveRowIndicatorKeyBase(row)
          return indicatorKey ? t(`planningDashboard.cards.${indicatorKey}.title`) : ""
        }
        default:
          return ""
      }
    }

    return [...orderRowsVisible].sort((a, b) => {
      const aValue = getSortValue(a).trim().toLowerCase()
      const bValue = getSortValue(b).trim().toLowerCase()
      if (aValue === bValue) return 0
      return (
        aValue.localeCompare(bValue, undefined, { numeric: true, sensitivity: "base" }) *
        direction
      )
    })
  }, [orderRowsVisible, orderSort, t, fApplied.fecha])

  const toggleCardFilter = (id: Exclude<CardFilter, null>) => {
    setCardFilter((current) => (current === id ? null : id))
  }

  const toggleOrderSort = (key: OrderSortKey) => {
    setOrderSort((current) => {
      if (!current || current.key !== key) return { key, direction: "asc" }
      if (current.direction === "asc") return { key, direction: "desc" }
      return null
    })
  }

  const getAriaSort = (key: OrderSortKey) => {
    if (!orderSort || orderSort.key !== key) return "none"
    return orderSort.direction === "asc" ? "ascending" : "descending"
  }

  const SortHeader = ({
    label,
    sortKey,
    align = "start",
  }: {
    label: string
    sortKey: OrderSortKey
    align?: "start" | "center" | "end"
  }) => {
    const isActive = orderSort?.key === sortKey
    const direction = isActive ? orderSort.direction : null
    const justify =
      align === "center" ? "center" : align === "end" ? "flex-end" : "flex-start"

    return (
      <Button
        variant="ghost"
        size="xs"
        w="full"
        justifyContent={justify}
        onClick={() => toggleOrderSort(sortKey)}
        px={1}
      >
        <HStack gap={1}>
          <Text as="span">{label}</Text>
          <Icon
            as={FiChevronDown}
            opacity={isActive ? 1 : 0.35}
            transform={direction === "asc" ? "rotate(180deg)" : "none"}
            transition="transform 0.2s, opacity 0.2s"
          />
        </HStack>
      </Button>
    )
  }

  const percentOf = (value: number, totalVal: number) =>
    totalVal ? Math.round((value / totalVal) * 100) : 0

  const formatDateTime = (value?: string | null) => {
    if (!value) return "-"
    const s = String(value)
    const date = s.slice(0, 10)
    const time = s.slice(11, 16)
    return time ? `${date} - ${time}` : date
  }

  const resolveRowIndicatorKey = (row: OrderRow): Exclude<CardFilter, null> | null =>
    cardFilter ? cardFilter : resolveRowIndicatorKeyBase(row)

  const resolveRowIndicatorColor = (row: OrderRow) => {
    const key = resolveRowIndicatorKey(row)
    return key ? dashboardCardColors[key] : "gray.200"
  }

  const showClosedZone =
    orderRowsVisible.length === 0 &&
    cardFilter !== "new" &&
    fApplied.zonaIds.length === 1 &&
    isZonaCerrada

  const showEmptyList = orderRowsVisible.length === 0 && !showClosedZone

  const percentOfTotalLabel = t("planningDashboard.cards.percent.ofTotal")
  const percentOfConfirmedLabel = t("planningDashboard.cards.percent.ofConfirmed")
  const percentOfPlannedLabel = t("planningDashboard.cards.percent.ofPlanned")
  const percentNaLabel = t("planningDashboard.cards.percent.na")

  const formatCardValue = (count: number, percent: number | null) =>
    percent === null ? `${count} (${percentNaLabel})` : `${count} (${percent}%)`

  const cardItems = [
    {
      id: "pending" as const,
      title: t("planningDashboard.cards.pending.title"),
      tooltip: t("planningDashboard.cards.pending.tooltip"),
      count: metrics.pendientes,
      percent: percentOf(metrics.pendientes, metrics.total),
      percentLabel: percentOfTotalLabel,
    },
    {
      id: "withTeam" as const,
      title: t("planningDashboard.cards.withTeam.title"),
      tooltip: t("planningDashboard.cards.withTeam.tooltip"),
      count: metrics.conEquipo,
      percent: percentOf(metrics.conEquipo, metrics.confirmadasTotal),
      percentLabel: percentOfConfirmedLabel,
    },
    {
      id: "withoutTeam" as const,
      title: t("planningDashboard.cards.withoutTeam.title"),
      tooltip: t("planningDashboard.cards.withoutTeam.tooltip"),
      count: metrics.sinEquipo,
      percent: percentOf(metrics.sinEquipo, metrics.confirmadasTotal),
      percentLabel: percentOfConfirmedLabel,
    },
    {
      id: "done" as const,
      title: t("planningDashboard.cards.done.title"),
      tooltip: t("planningDashboard.cards.done.tooltip"),
      count: metrics.ejecutadas,
      percent: percentOf(metrics.ejecutadas, metrics.confirmadasTotal),
      percentLabel: percentOfConfirmedLabel,
    },
    {
      id: "new" as const,
      title: t("planningDashboard.cards.new.title"),
      tooltip: t("planningDashboard.cards.new.tooltip"),
      count: metrics.nuevas,
      percent: null,
      percentLabel: percentNaLabel,
    },
    {
      id: "cancelled" as const,
      title: t("planningDashboard.cards.cancelled.title"),
      tooltip: t("planningDashboard.cards.cancelled.tooltip"),
      count: metrics.canceladas,
      percent: percentOf(metrics.canceladas, metrics.total),
      percentLabel: percentOfPlannedLabel,
    },
  ]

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
                            min={HOY}
                            onChange={(e) =>
                              setFDraft({ ...fDraft, fecha: clampFecha(e.target.value) })
                            }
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
                            min={HOY}
                            onChange={(e) =>
                              setFDraft({ ...fDraft, fecha: clampFecha(e.target.value) })
                            }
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

              </>
            )
          })()}
        </Box>
      </Box>


      {
        hasError ? (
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
            {/* Fichas */}
            <Grid
              templateColumns={{
                base: "repeat(1, 1fr)",
                sm: "repeat(2, 1fr)",
                md: "repeat(3, 1fr)",
                lg: "repeat(3, 1fr)",
                xl: "repeat(6, 1fr)",
              }}
              gap={4}
              mb={4}
              opacity={isPlaceholderData ? 0.6 : 1}
            >
              {cardItems.map((card) => {
                const isActive = cardFilter === card.id
                return (
                  <Stat.Root
                    key={card.id}
                    border="1px solid"
                    borderColor={isActive ? "blue.400" : "var(--chakra-colors-border)"}
                    p={3}
                    borderRadius="lg"
                    bg={dashboardCardColors[card.id] ?? "white"}
                    cursor="pointer"
                    boxShadow={isActive ? "md" : "sm"}
                    transition="box-shadow 0.2s, border-color 0.2s"
                    title={card.tooltip}
                    role="button"
                    tabIndex={0}
                    aria-pressed={isActive}
                    onClick={() => toggleCardFilter(card.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault()
                        toggleCardFilter(card.id)
                      }
                    }}
                    _hover={{ boxShadow: "md" }}
                  >
                    <Stat.Label>{card.title}</Stat.Label>
                    <Stat.ValueText>{formatCardValue(card.count, card.percent)}</Stat.ValueText>
                    <Stat.HelpText>{card.percentLabel}</Stat.HelpText>
                  </Stat.Root>
                )
              })}
            </Grid>

            {/* Órdenes del día */}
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
                      <Table.ColumnHeader aria-sort={getAriaSort("codigo")}>
                        <SortHeader
                          label={t("planningDashboard.table.columns.order")}
                          sortKey="codigo"
                        />
                      </Table.ColumnHeader>
                      <Table.ColumnHeader aria-sort={getAriaSort("responsableNombre")}>
                        <SortHeader
                          label={t("planningDashboard.table.columns.responsible")}
                          sortKey="responsableNombre"
                        />
                      </Table.ColumnHeader>
                      <Table.ColumnHeader aria-sort={getAriaSort("fechaCreacion")}>
                        <SortHeader
                          label={t("planningDashboard.table.columns.createdAt")}
                          sortKey="fechaCreacion"
                        />
                      </Table.ColumnHeader>
                      <Table.ColumnHeader aria-sort={getAriaSort("servicios")}>
                        <SortHeader
                          label={t("planningDashboard.table.columns.service")}
                          sortKey="servicios"
                        />
                      </Table.ColumnHeader>
                      <Table.ColumnHeader aria-sort={getAriaSort("zonas")}>
                        <SortHeader
                          label={t("planningDashboard.table.columns.zone")}
                          sortKey="zonas"
                        />
                      </Table.ColumnHeader>
                      <Table.ColumnHeader aria-sort={getAriaSort("servicioFechas")}>
                        <SortHeader
                          label={t("planningDashboard.table.columns.serviceDate")}
                          sortKey="servicioFechas"
                        />
                      </Table.ColumnHeader>
                      <Table.ColumnHeader textAlign="center" aria-sort={getAriaSort("estado")}>
                        <SortHeader
                          label={t("planningDashboard.table.columns.color")}
                          sortKey="estado"
                          align="center"
                        />
                      </Table.ColumnHeader>
                      <Table.ColumnHeader textAlign="center">
                        {t("planningDashboard.table.columns.actions")}
                      </Table.ColumnHeader>
                    </Table.Row>
                  </Table.Header>

                  <Table.Body>
                    {orderRowsSorted.map((row) => {
                      const indicatorKey = resolveRowIndicatorKey(row)
                      const indicatorColor = resolveRowIndicatorColor(row)
                      const indicatorTitle = indicatorKey
                        ? t(`planningDashboard.cards.${indicatorKey}.title`)
                        : "-"

                      return (
                        <Table.Row key={row.id}>
                          <Table.Cell>
                            <Text fontWeight="semibold" whiteSpace="nowrap">
                              {row.codigo}
                            </Text>
                          </Table.Cell>
                          <Table.Cell>
                            <Text whiteSpace="nowrap">{row.responsableNombre || "-"}</Text>
                          </Table.Cell>
                          <Table.Cell>{formatDateTime(row.fechaCreacion)}</Table.Cell>
                          <Table.Cell>
                            {row.servicios.length === 0 ? (
                              "-"
                            ) : (
                              <HStack gap={2} wrap="wrap">
                                {row.servicios.map((servicio) => (
                                  <Tag.Root
                                    key={`${row.id}-srv-${servicio}`}
                                    size="sm"
                                    variant="subtle"
                                  >
                                    {servicio}
                                  </Tag.Root>
                                ))}
                              </HStack>
                            )}
                          </Table.Cell>
                          <Table.Cell>
                            {row.zonas.length === 0 ? (
                              "-"
                            ) : (
                              <HStack gap={2} wrap="wrap">
                                {row.zonas.map((zona) => (
                                  <Tag.Root
                                    key={`${row.id}-zon-${zona}`}
                                    size="sm"
                                    variant="subtle"
                                  >
                                    {zona}
                                  </Tag.Root>
                                ))}
                              </HStack>
                            )}
                          </Table.Cell>
                          <Table.Cell>
                            {row.servicioFechas.length === 0 ? (
                              "-"
                            ) : (
                              <HStack gap={2} wrap="wrap">
                                {row.servicioFechas.map((fecha) => (
                                  <Tag.Root
                                    key={`${row.id}-fecha-${fecha}`}
                                    size="sm"
                                    variant="subtle"
                                  >
                                    {fecha}
                                  </Tag.Root>
                                ))}
                              </HStack>
                            )}
                          </Table.Cell>
                          <Table.Cell textAlign="center">
                            <Box
                              px={2}
                              py={1}
                              borderRadius="md"
                              bg={indicatorColor}
                              border="1px solid"
                              borderColor="gray.300"
                              mx="auto"
                              title={indicatorTitle}
                              fontSize="xs"
                              fontWeight="semibold"
                              whiteSpace="nowrap"
                              display="inline-block"
                            >
                              {indicatorTitle}
                            </Box>
                          </Table.Cell>
                          <Table.Cell>
                            <HStack gap={2} justify="center">
                              <Button
                                size="xs"
                                onClick={() =>
                                  navigate({
                                    to: "/$dominio/planning/orders/$id",
                                    params: {
                                      dominio: dominio!,
                                      id: String(row.id),
                                    },
                                  })
                                }
                                gap={2}
                              >
                                <FiEye />
                                {t("planningDashboard.buttons.viewOrder")}
                              </Button>
                            </HStack>
                          </Table.Cell>
                        </Table.Row>
                      )
                    })}
                  </Table.Body>
                </Table.Root>

                {showClosedZone && (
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

                {showEmptyList && (
                  <Box p={4}>
                    <Text color="gray.600">
                      {t("planningDashboard.table.noAssignments")}
                    </Text>
                  </Box>
                )}
              </Box>
            </Box>

          </>
        )
      }
    </Container >
  )
}

export default PlanningDashboardPage
