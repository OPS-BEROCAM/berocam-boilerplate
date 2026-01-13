// =============================
// src/routes/$dominio/planning/orders/index.tsx
// Lista de Órdenes + filtros + paginación (querystring)
// =============================
import { createRoute, useNavigate, redirect } from "@tanstack/react-router"
import { DominioLayoutRoute } from "../../_layout"
import React, { useMemo, useState, useEffect, useCallback } from "react"
import { useQuery } from "@tanstack/react-query"
import {
  Box,
  Button,
  Container,
  Flex,
  Heading,
  HStack,
  Spinner,
  Table,
  Tag,
  Text,
  Input,
  Popover,
  Icon,
} from "@chakra-ui/react"
import {
  FiSearch,
  FiChevronDown,
  FiEye,
  FiFilePlus,
  FiRefreshCcw,
  FiXCircle,
  FiEyeOff,
} from "react-icons/fi"
import { z } from "zod"

import {
  PaginationItems,
  PaginationNextTrigger,
  PaginationPrevTrigger,
  PaginationRoot,
} from "@/components/ui/pagination"

import {
  AsignacionesService,
  OrdenServicioService,
  ServiciosService,
  type UserPublic,
} from "@/client"
import { useDominio } from "@/hooks/useDominio"
import { useTranslation } from "react-i18next"
import {
  RouteTemplate,
  isRouteAllowedForRole,
  mapRawRole,
  getHomeRouteForRole,
} from "@/security/rolePermissions"
import AssignmentModal from "../AssignmentModal"

/* Paginación en querystring */
const ordersSearchSchema = z.object({
  page: z.number().catch(1),
})
type OrdersSearch = z.infer<typeof ordersSearchSchema>

const PER_PAGE = 6

type StatusFilter = "" | "pending" | "withTeam" | "withoutTeam" | "done" | "cancelled"

type SortDirection = "asc" | "desc"

type OrderSortKey =
  | "codigo"
  | "cuenta"
  | "direccion"
  | "fechaCreacion"
  | "servicios"
  | "fechaAsignacion"
  | "estado"

type OrderSortState = {
  key: OrderSortKey
  direction: SortDirection
}

export const DominioPlanningOrdersListRoute = createRoute({
  path: "/planning/orders",
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
    const qc = context.queryClient
    const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
    const role = mapRawRole(currentUser?.role_name)

    if (!isRouteAllowedForRole(role, RouteTemplate.PLANNING_ORDERS)) {
      const to = getHomeRouteForRole(role)
      throw redirect({
        to,
        params: { dominio: params.dominio },
        replace: true,
      })
    }
  },
  validateSearch: (search) => ordersSearchSchema.parse(search),
  component: OrdersListPage,
})

// === Colores para etiquetas de estado (alineadas con dashboard) ===
const confirmacionColors: Record<string, string> = {
  pendiente: "#fef3c7",
  confirmado: "#d1fae5",
  realizado: "#e0e7ff",
}

const dashboardCardColors = {
  pending: confirmacionColors.pendiente,
  withTeam: "#d1fae5",
  withoutTeam: "#fee2e2",
  done: confirmacionColors.realizado,
  new: "#e0f2fe",
  cancelled: "#fee2e2",
} as const

type DashboardIndicatorKey = keyof typeof dashboardCardColors
const capitalize = (s?: string) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "")

const resolveEstadoConfirmacion = (asignaciones?: any[]): string | null => {
  const list = Array.isArray(asignaciones) ? asignaciones : []
  const statusRank: Record<string, number> = {
    pendiente: 0,
    confirmado: 1,
    realizado: 2,
  }
  let estado: string | null = null
  let estadoRank = Number.POSITIVE_INFINITY

  list.forEach((a: any) => {
    const valor = a?.estado_confirmacion
    if (valor && statusRank[valor] !== undefined && statusRank[valor] < estadoRank) {
      estadoRank = statusRank[valor]
      estado = String(valor)
    }
  })

  return estado
}

const resolveOrderIndicatorKey = (
  orden: any,
  asignaciones?: any[],
): DashboardIndicatorKey | null => {
  const estadoOrden = String(orden?.estado ?? "")
  const estadoConfirmacion = resolveEstadoConfirmacion(asignaciones)
  const hasEquipo = Boolean(orden?.responsable_recurso_id)

  if (estadoOrden === "cancelada") return "cancelled"
  if (estadoConfirmacion === "realizado") return "done"
  if (estadoConfirmacion === "pendiente") return "pending"
  if (estadoConfirmacion === "confirmado") {
    return hasEquipo ? "withTeam" : "withoutTeam"
  }

  if (estadoOrden === "finalizada") return "done"
  if (estadoOrden === "confirmada" || estadoOrden === "reagendada") {
    return hasEquipo ? "withTeam" : "withoutTeam"
  }
  if (estadoOrden === "pendiente") return "pending"

  return null
}

const pickAssignmentForDisplay = (asignaciones?: any[]) => {
  const list = Array.isArray(asignaciones) ? asignaciones : []
  if (list.length === 0) return null

  const toTS = (a: any) => {
    const fecha = String(a?.fecha ?? "")
    if (!fecha) return 0
    const hora = String(a?.hora_inicio ?? "")
    const hhmm = hora.length >= 5 ? hora.slice(0, 5) : hora
    const iso = `${fecha}T${hhmm || "00:00"}:00`
    const t = Date.parse(iso)
    return Number.isNaN(t) ? 0 : t
  }

  const now = Date.now()
  const withFecha = list.filter((a: any) => a?.fecha)
  if (withFecha.length === 0) return null

  const todayStr = new Date().toISOString().slice(0, 10)
  const delDia = withFecha.filter((a: any) => String(a?.fecha) === todayStr)
  if (delDia.length) {
    const chosen = delDia.reduce((best: any, a: any) => {
      const delta = Math.abs(toTS(a) - now)
      const bestDelta = Math.abs(toTS(best) - now)
      return delta < bestDelta ? a : best
    }, delDia[0])
    const fecha = String(chosen?.fecha ?? "").slice(0, 10)
    if (!fecha) return null
    return chosen
  }

  const sorted = [...withFecha].sort((a, b) => {
    const ta = toTS(a)
    const tb = toTS(b)
    const aFuture = ta >= now
    const bFuture = tb >= now
    if (aFuture !== bFuture) return aFuture ? -1 : 1
    const da = Math.abs(ta - now)
    const db = Math.abs(tb - now)
    if (da !== db) return da - db
    return ta - tb
  })

  const chosen = sorted[0]
  const fecha = String(chosen?.fecha ?? "").slice(0, 10)
  if (!fecha) return null
  return chosen
}

const resolveAssignmentDateTime = (asignaciones?: any[]): string => {
  const chosen = pickAssignmentForDisplay(asignaciones)
  if (!chosen) return "-"
  const fecha = String(chosen?.fecha ?? "").slice(0, 10)
  const hora = String(chosen?.hora_inicio ?? "").slice(0, 5)
  if (!fecha) return "-"
  return hora ? `${fecha} · ${hora}` : fecha
}

const resolveAssignmentSortTs = (asignaciones?: any[]): number => {
  const chosen = pickAssignmentForDisplay(asignaciones)
  if (!chosen) return 0
  const fecha = String(chosen?.fecha ?? "").slice(0, 10)
  if (!fecha) return 0
  const hora = String(chosen?.hora_inicio ?? "").slice(0, 5)
  const iso = `${fecha}T${hora || "00:00"}:00`
  const ts = Date.parse(iso)
  return Number.isNaN(ts) ? 0 : ts
}

// Normaliza una asignación para garantizar fecha/hora_inicio (prefiere campos explícitos)
const normalizeAsignacion = (a: any) => {
  if (!a) return a
  if (a.fecha && a.hora_inicio) return a
  const startUtc = a.start_utc || a.startUtc
  if (!startUtc) return a
  const d = new Date(startUtc)
  if (Number.isNaN(d.getTime())) return a
  const fecha = d.toISOString().slice(0, 10)
  const hora = d.toISOString().slice(11, 16)
  return { ...a, fecha: a.fecha || fecha, hora_inicio: a.hora_inicio || `${hora}:00` }
}

// ======= SearchableSelect (con textos truncados) =======
type Opt = { id: string; descripcion: string; searchableText?: string }

function SearchableSelect({
  label,
  placeholder,
  options,
  value,
  onChange,
  minW = "150px",
  disabled = false,
  isLoading = false,
}: {
  label?: string
  placeholder?: string
  options: Opt[]
  value: string
  onChange: (id: string) => void
  minW?: string | number
  disabled?: boolean
  isLoading?: boolean
}) {
  const { t } = useTranslation("$dominio")

  const [query, setQuery] = useState("")
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return options
    return options.filter((o) => {
      const tText = (o.searchableText ?? o.descripcion ?? "").toLowerCase()
      return tText.includes(q)
    })
  }, [query, options])

  const selectedLabel = useMemo(
    () => options.find((o) => String(o.id) === String(value))?.descripcion ?? "",
    [options, value],
  )

  const effectivePlaceholder = placeholder ?? t("planningOrdersIndex.searchableSelect.placeholder")

  return (
    <Box minW={minW} w="100%" whiteSpace="normal" overflow="hidden">
      {label ? (
        <Text mb={1} color="gray.600" fontSize="sm">
          {label}
        </Text>
      ) : null}

      <Popover.Root>
        <Popover.Trigger disabled={disabled}>
          <Button variant="outline" size="sm" w="full" disabled={disabled} loading={isLoading}>
            <HStack w="full" justify="space-between">
              <Text
                color={selectedLabel ? "inherit" : "gray.500"}
                css={{
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                  display: "block",
                  maxWidth: "calc(100% - 18px)",
                }}
                title={selectedLabel || effectivePlaceholder}
              >
                {selectedLabel || effectivePlaceholder}
              </Text>
              <Icon as={FiChevronDown} />
            </HStack>
          </Button>
        </Popover.Trigger>

        <Popover.Positioner>
          <Popover.Content w={{ base: "xs", sm: "sm", md: "md" }}>
            <Popover.Body>
              <HStack mb={2}>
                <Input
                  size="sm"
                  placeholder={t("planningOrdersIndex.searchableSelect.searchPlaceholder")}
                  value={query}
                  onChange={(e) => setQuery(e.currentTarget.value)}
                />
              </HStack>

              <Box maxH="240px" overflowY="auto" pr={1}>
                {filtered.length === 0 ? (
                  <Text color="gray.500" fontSize="sm">
                    {t("planningOrdersIndex.searchableSelect.noResults")}
                  </Text>
                ) : (
                  filtered.map((opt) => (
                    <Popover.CloseTrigger key={opt.id} asChild>
                      <Button
                        variant="ghost"
                        size="sm"
                        w="full"
                        justifyContent="flex-start"
                        onClick={() => onChange(opt.id)}
                      >
                        <HStack gap={2}>
                          <Box
                            w="10px"
                            h="10px"
                            borderRadius="full"
                            borderWidth="1px"
                            borderColor="gray.300"
                            bg={String(opt.id) === String(value) ? "gray.700" : "transparent"}
                          />
                          <Text overflow="hidden" textOverflow="ellipsis" whiteSpace="nowrap">
                            {opt.descripcion}
                          </Text>
                        </HStack>
                      </Button>
                    </Popover.CloseTrigger>
                  ))
                )}
              </Box>

              <HStack mt={3} justify="space-between">
                <Button
                  size="xs"
                  variant="ghost"
                  onClick={() => {
                    onChange("")
                    setQuery("")
                  }}
                >
                  {t("planningOrdersIndex.searchableSelect.clear")}
                </Button>
                <Popover.CloseTrigger asChild>
                  <Button size="xs" variant="subtle">
                    {t("planningOrdersIndex.searchableSelect.done")}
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

// ======= Helpers cuenta facturación =======
function tipoBonito(tipo: string | undefined, t: (key: string) => string) {
  const tt = String(tipo || "").toLowerCase()
  if (tt === "persona") return t("planningOrdersIndex.billingAccount.person")
  if (tt === "empresa") return t("planningOrdersIndex.billingAccount.company")
  return capitalize(tipo || "—")
}

function cuentaFacturacionNodeYTexto(c: any, t: (key: string) => string) {
  const tipoRaw = c?.tipo_cuenta
  const tipoFmt = tipoBonito(tipoRaw, t)
  const nombre = String(c?.nombre ?? "").trim() || "—"
  const ap1 = String(c?.apellido_1 ?? "").trim()
  const ap2 = String(c?.apellido_2 ?? "").trim()
  const doc = String(c?.numero_documento ?? "").trim()
  const isPersona = String(tipoRaw || "").toLowerCase() === "persona"
  const isEmpresa = String(tipoRaw || "").toLowerCase() === "empresa"
  const extra = isPersona ? [ap1, ap2].filter(Boolean).join(" ") : isEmpresa ? doc : ""

  const texto = `${tipoFmt} - ${nombre}${extra ? ` ${extra}` : ""}`
  const node = (
    <>
      <Text as="span" fontWeight="bold">
        {tipoFmt}
      </Text>
      {` - ${nombre}${extra ? ` ${extra}` : ""}`}
    </>
  )
  return { node, texto }
}

// ======= formato completo de dirección =======
function formatDireccion(d?: any): string {
  if (!d) return "—"
  const calleNum = [
    d?.calle,
    d?.numero_calle != null && d?.numero_calle !== "" ? String(d.numero_calle) : "",
  ]
    .filter(Boolean)
    .join(" ")
  const parts = [calleNum, d?.referencia, d?.sector, d?.poblacion, d?.provincia, d?.codigo_postal]
    .map((x) => (x ?? "").toString().trim())
    .filter(Boolean)

  return parts.length ? parts.join(", ") : String(d?.etiqueta ?? "").trim() || "—"
}

// ======= Filtros =======
type FiltersDraft = {
  q: string
  estado: StatusFilter
  servicioId: string
  fromDate: string
  toDate: string
}

const DEFAULT_FILTERS: FiltersDraft = {
  q: "",
  estado: "",
  servicioId: "",
  fromDate: "",
  toDate: "",
}

/* ===== Barra de filtros (estilo monitor) ===== */
const OrdersFilterBar = React.memo(function OrdersFilterBar({
  value,
  onChange,
  onSubmit,
  onReset,
  isOpen,
  serviciosOptions,
  estadosOptions,
}: {
  value: FiltersDraft
  onChange: (f: FiltersDraft) => void
  onSubmit: () => void
  onReset: () => void
  isOpen: boolean
  serviciosOptions: Opt[]
  estadosOptions: Opt[]
}) {
  const { t } = useTranslation("$dominio")

  if (!isOpen) return null
  const v = value

  return (
    <Box
      display="grid"
      gridTemplateColumns={{
        base: "1fr",
        md: "300px 130px 130px minmax(180px,1fr) 140px max-content",
      }}
      gap={3}
      alignItems="end"
    >
      <Box maxW="300px" w="100%" overflow="hidden">
        <Text mb={1} color="gray.600" fontSize="sm">
          {t("planningOrdersIndex.filters.search.label")}
        </Text>
        <Box position="relative">
          <Input
            placeholder={t("planningOrdersIndex.filters.search.placeholder")}
            value={v.q}
            onChange={(e) => onChange({ ...v, q: e.currentTarget.value })}
            size="sm"
            borderColor="gray.300"
            autoComplete="off"
          />
        </Box>
      </Box>

      <Box maxW="130px" w="100%">
        <Text mb={1} color="gray.600" fontSize="sm">
          {t("planningOrdersIndex.filters.fromDate")}
        </Text>
        <Input
          type="date"
          value={v.fromDate}
          onChange={(e) => onChange({ ...v, fromDate: e.currentTarget.value })}
          size="sm"
          borderColor="gray.300"
        />
      </Box>

      <Box maxW="130px" w="100%">
        <Text mb={1} color="gray.600" fontSize="sm">
          {t("planningOrdersIndex.filters.toDate")}
        </Text>
        <Input
          type="date"
          value={v.toDate}
          onChange={(e) => onChange({ ...v, toDate: e.currentTarget.value })}
          size="sm"
          borderColor="gray.300"
        />
      </Box>

      <Box minW="180px" w="100%" overflow="hidden">
        <SearchableSelect
          label={t("planningOrdersIndex.filters.service.label")}
          options={serviciosOptions}
          value={v.servicioId}
          onChange={(id) => onChange({ ...v, servicioId: id })}
          minW="180px"
        />
      </Box>

      <Box minW="140px" w="100%" overflow="hidden">
        <SearchableSelect
          label={t("planningOrdersIndex.filters.status.label")}
          options={estadosOptions}
          value={v.estado}
          onChange={(id) => onChange({ ...v, estado: id as StatusFilter })}
          minW="140px"
        />
      </Box>

      <HStack gap={2} justifySelf="end" whiteSpace="nowrap">
        <Button size="sm" variant="solid" onClick={onSubmit}>
          <HStack gap={2}>
            <Icon as={FiSearch} />
            <span>{t("planningOrdersIndex.filters.actions.search")}</span>
          </HStack>
        </Button>
        <Button size="sm" variant="ghost" onClick={onReset}>
          <HStack gap={2}>
            <Icon as={FiXCircle} />
            <span>{t("planningOrdersIndex.filters.actions.reset")}</span>
          </HStack>
        </Button>
      </HStack>
    </Box>
  )
})

function OrdersListPage() {
  const dominio = useDominio()
  const navigate = useNavigate({ from: DominioPlanningOrdersListRoute.fullPath })
  const { t } = useTranslation("$dominio")

  const { page } = DominioPlanningOrdersListRoute.useSearch() as OrdersSearch
  const setPage = (nextPage: number) => navigate({ search: { page: nextPage } as OrdersSearch })

  const { data: servicios } = useQuery({
    queryKey: ["servicios"],
    queryFn: () => ServiciosService.serviciosListarServicios(),
    staleTime: 5 * 60_000,
  })

  const { data: ordenes, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ["ordenes"],
    queryFn: () => OrdenServicioService.ordenServicioListarOrdenesServicio(),
    staleTime: 0,
    refetchOnMount: "always",
  })

  // ====== Filtros: draft vs applied (estables) ======
  const [filtersOpen, setFiltersOpen] = useState(true)
  const [draft, setDraft] = useState<FiltersDraft>(DEFAULT_FILTERS)
  const [applied, setApplied] = useState<FiltersDraft>(DEFAULT_FILTERS)
  const [orderSort, setOrderSort] = useState<OrderSortState | null>(null)
  const [assignModalOpen, setAssignModalOpen] = useState(false)
  const [assignOrderId, setAssignOrderId] = useState<string>("")

  const estadosOptions: Opt[] = useMemo(
    () => [
      { id: "", descripcion: t("planningOrdersIndex.filters.status.all") },
      {
        id: "pending",
        descripcion: t("planningDashboard.cards.pending.title"),
      },
      {
        id: "withTeam",
        descripcion: t("planningDashboard.cards.withTeam.title"),
      },
      {
        id: "withoutTeam",
        descripcion: t("planningDashboard.cards.withoutTeam.title"),
      },
      {
        id: "done",
        descripcion: t("planningDashboard.cards.done.title"),
      },
      {
        id: "cancelled",
        descripcion: t("planningDashboard.cards.cancelled.title"),
      },
    ],
    [t],
  )

  const serviciosOptions: Opt[] = useMemo(
    () => [
      { id: "", descripcion: t("planningOrdersIndex.filters.service.all") },
      ...(((servicios ?? []) as any[]) || []).map((s: any) => ({
        id: String(s.id),
        descripcion: s.nombre ?? String(s.id),
      })),
    ],
    [servicios, t],
  )

  const servicioName = useMemo(() => {
    const map = new Map<string, string>()
    ;(servicios ?? []).forEach((s: any) =>
      map.set(String(s.id), s.nombre ?? String(s.id)),
    )
    return (id: string) => map.get(String(id)) ?? String(id).slice(0, 6)
  }, [servicios])

  // ====== Helpers fecha/hora sobre fecha_creacion ======
  const toCreationTs = (o: any) => {
    const raw = o?.fecha_creacion
    if (!raw) return { ts: 0, hhmm: "" }
    const s = String(raw)
    const norm = s.length > 24 ? s.slice(0, 23) : s
    const tNum = Date.parse(norm)
    const hhmm = s.slice(11, 16) || ""
    return { ts: Number.isNaN(tNum) ? 0 : tNum, hhmm }
  }

  const statusLabel = useCallback(
    (estado?: string | null) =>
      estado ? t(`planningOrdersIndex.status.${estado}`, capitalize(estado)) : "",
    [t],
  )

  // ====== Filtrado cuenta-side ======
  const statusFilter = applied.estado
  const needsAssignmentsForSort =
    orderSort?.key === "fechaAsignacion" || orderSort?.key === "estado"
  const useAssignmentsFromAll = Boolean(statusFilter) || needsAssignmentsForSort

  const ordenesBaseFiltered = useMemo(() => {
    const list = ((ordenes ?? []) as any[]).slice()

    const q = (applied.q || "").toLowerCase().trim()
    const servicioId = applied.servicioId
    const fromD = applied.fromDate ? new Date(`${applied.fromDate}T00:00:00`).getTime() : undefined
    const toD = applied.toDate ? new Date(`${applied.toDate}T23:59:59`).getTime() : undefined

    const keep = (o: any) => {
      if (q) {
        const codigoText = String(o.codigo ?? "").toLowerCase()
        const dirText = formatDireccion(o?.direccion).toLowerCase()
        const { texto: cuentaText } = cuentaFacturacionNodeYTexto(o?.cuenta ?? {}, t)
        const hay =
          codigoText.includes(q) ||
          dirText.includes(q) ||
          cuentaText.toLowerCase().includes(q)
        if (!hay) return false
      }

      if (servicioId) {
        const ids = (o.detalles ?? []).map((d: any) => String(d.servicio_id))
        if (!ids.includes(servicioId)) return false
      }

      const { ts } = toCreationTs(o)
      if (fromD !== undefined && ts < fromD) return false
      if (toD !== undefined && ts > toD) return false
      return true
    }

    const out = list.filter(keep)
    out.sort((a, b) => toCreationTs(b).ts - toCreationTs(a).ts)
    return out
  }, [ordenes, applied, t])

  const baseOrderIds = useMemo(
    () => ordenesBaseFiltered.map((o: any) => String(o.id)),
    [ordenesBaseFiltered],
  )

  const { data: asignacionesByOrdenFilter = {} } = useQuery<Record<string, any[]>>({
    queryKey: ["asignaciones-por-orden-filter", baseOrderIds],
    enabled: useAssignmentsFromAll && baseOrderIds.length > 0,
    queryFn: async () => {
      const entries = await Promise.all(
        baseOrderIds.map(async (id) => {
          const asignaciones = await AsignacionesService.asignacionesListarPorOrden(id)
          const norm = Array.isArray(asignaciones)
            ? asignaciones.map(normalizeAsignacion)
            : []
          return [id, norm] as const
        }),
      )
      return Object.fromEntries(entries)
    },
    staleTime: 0,
    refetchOnMount: "always",
  })

  const ordenesFiltradas = useMemo(() => {
    if (!statusFilter) return ordenesBaseFiltered

    return ordenesBaseFiltered.filter((o: any) => {
      const asignaciones = asignacionesByOrdenFilter[String(o.id)] ?? []
      return resolveOrderIndicatorKey(o, asignaciones) === statusFilter
    })
  }, [ordenesBaseFiltered, statusFilter, asignacionesByOrdenFilter])

  const ordenesSorted = useMemo(() => {
    if (!orderSort) return ordenesFiltradas

    const { key, direction } = orderSort
    const factor = direction === "asc" ? 1 : -1

    const getSortValue = (o: any) => {
      switch (key) {
        case "codigo":
          return String(o.codigo ?? "")
        case "cuenta":
          return cuentaFacturacionNodeYTexto(o?.cuenta ?? {}, t).texto
        case "direccion":
          return formatDireccion(o?.direccion)
        case "fechaCreacion":
          return toCreationTs(o).ts
        case "servicios": {
          const ids = (o.detalles ?? []).map((d: any) => String(d.servicio_id))
          const names = ids.map((id: string) => servicioName(id)).filter(Boolean)
          return names.sort((a: string, b: string) => a.localeCompare(b)).join(" | ")
        }
        case "fechaAsignacion": {
          const asignaciones = asignacionesByOrdenFilter[String(o.id)] ?? []
          return resolveAssignmentSortTs(asignaciones)
        }
        case "estado": {
          const asignaciones = asignacionesByOrdenFilter[String(o.id)] ?? []
          const indicatorKey = resolveOrderIndicatorKey(o, asignaciones)
          return indicatorKey
            ? t(`planningDashboard.cards.${indicatorKey}.title`)
            : statusLabel(o.estado) || ""
        }
        default:
          return ""
      }
    }

    return [...ordenesFiltradas].sort((a, b) => {
      const aValue = getSortValue(a)
      const bValue = getSortValue(b)

      if (typeof aValue === "number" && typeof bValue === "number") {
        if (aValue === bValue) return 0
        return (aValue - bValue) * factor
      }

      const aText = String(aValue ?? "").trim().toLowerCase()
      const bText = String(bValue ?? "").trim().toLowerCase()
      if (aText === bText) return 0
      return (
        aText.localeCompare(bText, undefined, { numeric: true, sensitivity: "base" }) * factor
      )
    })
  }, [
    ordenesFiltradas,
    orderSort,
    t,
    servicioName,
    asignacionesByOrdenFilter,
    statusLabel,
  ])

  // ====== Paginación client-side ======
  const count = ordenesSorted.length
  const totalPages = Math.max(1, Math.ceil(count / PER_PAGE))
  const safePage = Math.min(Math.max(1, page), totalPages)

  useEffect(() => {
    if (page !== safePage) setPage(safePage)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, safePage])

  const ordenesPaginadas = useMemo(() => {
    const start = (safePage - 1) * PER_PAGE
    return ordenesSorted.slice(start, start + PER_PAGE)
  }, [ordenesSorted, safePage])

  const pageOrderIds = useMemo(
    () => ordenesPaginadas.map((o: any) => String(o.id)),
    [ordenesPaginadas],
  )

  const { data: asignacionesByOrden = {} } = useQuery<Record<string, any[]>>({
    queryKey: ["asignaciones-por-orden", pageOrderIds],
    enabled: !useAssignmentsFromAll && pageOrderIds.length > 0,
    queryFn: async () => {
      const entries = await Promise.all(
        pageOrderIds.map(async (id) => {
          const asignaciones = await AsignacionesService.asignacionesListarPorOrden(id)
          const norm = Array.isArray(asignaciones)
            ? asignaciones.map(normalizeAsignacion)
            : []
          return [id, norm] as const
        }),
      )
      return Object.fromEntries(entries)
    },
    staleTime: 0,
    refetchOnMount: "always",
  })

  const applyFilters = () => setApplied(draft)
  const resetFilters = () => {
    setDraft(DEFAULT_FILTERS)
    setApplied(DEFAULT_FILTERS)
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

  return (
    <Container maxW="full" pb={6}>
      <HStack justify="space-between" mb={2}>
        <Heading size="lg">{t("planningOrdersIndex.title")}</Heading>
        <Button size="sm" variant="ghost" onClick={() => setFiltersOpen((v) => !v)}>
          <HStack gap={2}>
            <Icon as={filtersOpen ? FiEyeOff : FiEye} />
            <span>
              {filtersOpen
                ? t("planningOrdersIndex.filters.toggle.hide")
                : t("planningOrdersIndex.filters.toggle.show")}
            </span>
          </HStack>
        </Button>
      </HStack>

      <Text mb={4}>{t("planningOrdersIndex.description")}</Text>

      <Box mb={4} borderWidth="1px" borderRadius="lg" p={3} bg="white">
        <OrdersFilterBar
          value={draft}
          onChange={setDraft}
          onSubmit={() => {
            setPage(1)
            applyFilters()
          }}
          onReset={() => {
            setPage(1)
            resetFilters()
          }}
          isOpen={filtersOpen}
          serviciosOptions={serviciosOptions}
          estadosOptions={estadosOptions}
        />
      </Box>

      {/* Acciones secundarias */}
      <HStack gap={2} mb={3} wrap="wrap">
        <Button
          onClick={() =>
            navigate({
              to: "/$dominio/planning/orders/new",
              params: { dominio: dominio! },
              search: { zonaId: "", servicioId: "", opcionId: "", fecha: "", hora: "" },
            })
          }
        >
          <HStack gap={2}>
            <Icon as={FiFilePlus} />
            <span>{t("planningOrdersIndex.actions.newOrder")}</span>
          </HStack>
        </Button>

        <Button onClick={() => refetch()} loading={isFetching}>
          <HStack gap={2}>
            <Icon as={FiRefreshCcw} />
            <span>{t("planningOrdersIndex.actions.refresh")}</span>
          </HStack>
        </Button>
      </HStack>

      {isLoading ? (
        <Flex justify="center" py={10}>
          <Spinner size="lg" />
        </Flex>
      ) : error ? (
        <Box borderWidth="1px" p={4} borderRadius="lg" bg="red.50">
          {t("planningOrdersIndex.error.loading")}
        </Box>
      ) : (
        <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden">
          <Table.Root>
            <Table.Header>
              <Table.Row>
                <Table.ColumnHeader aria-sort={getAriaSort("codigo")}>
                  <SortHeader
                    label={t("planningOrdersIndex.table.columns.order")}
                    sortKey="codigo"
                  />
                </Table.ColumnHeader>
                <Table.ColumnHeader aria-sort={getAriaSort("cuenta")}>
                  <SortHeader
                    label={t("planningOrdersIndex.table.columns.billingAccount")}
                    sortKey="cuenta"
                  />
                </Table.ColumnHeader>
                <Table.ColumnHeader aria-sort={getAriaSort("direccion")}>
                  <SortHeader
                    label={t("planningOrdersIndex.table.columns.address")}
                    sortKey="direccion"
                  />
                </Table.ColumnHeader>
                <Table.ColumnHeader aria-sort={getAriaSort("fechaCreacion")}>
                  <SortHeader
                    label={t("planningOrdersIndex.table.columns.creationDateTime")}
                    sortKey="fechaCreacion"
                  />
                </Table.ColumnHeader>
                <Table.ColumnHeader aria-sort={getAriaSort("servicios")}>
                  <SortHeader
                    label={t("planningOrdersIndex.table.columns.services")}
                    sortKey="servicios"
                  />
                </Table.ColumnHeader>
                <Table.ColumnHeader aria-sort={getAriaSort("fechaAsignacion")}>
                  <SortHeader
                    label={t("planningOrdersIndex.table.columns.assignmentDateTime")}
                    sortKey="fechaAsignacion"
                  />
                </Table.ColumnHeader>
                <Table.ColumnHeader aria-sort={getAriaSort("estado")}>
                  <SortHeader
                    label={t("planningOrdersIndex.table.columns.status")}
                    sortKey="estado"
                  />
                </Table.ColumnHeader>
                <Table.ColumnHeader textAlign="left">
                  {t("planningOrdersIndex.table.columns.actions")}
                </Table.ColumnHeader>
              </Table.Row>
            </Table.Header>

            <Table.Body>
              {ordenesPaginadas.map((o: any) => {
                const codigo = o.codigo
                const fecha = o.fecha_creacion?.slice(0, 10)
                const hora = o.fecha_creacion?.slice(11, 16) ?? ""
                const serviciosIds = (o.detalles ?? []).map((d: any) => String(d.servicio_id))
                const { node: cuentaNode } = cuentaFacturacionNodeYTexto(o?.cuenta ?? {}, t)
                const orderAsignaciones = useAssignmentsFromAll
                  ? asignacionesByOrdenFilter[String(o.id)] ?? []
                  : asignacionesByOrden[String(o.id)] ?? []
                const indicatorKey = resolveOrderIndicatorKey(o, orderAsignaciones)
                const indicatorLabel = indicatorKey
                  ? t(`planningDashboard.cards.${indicatorKey}.title`)
                  : statusLabel(o.estado) || "—"
                const indicatorColor = indicatorKey ? dashboardCardColors[indicatorKey] : "gray.100"
                const assignmentDateTime = resolveAssignmentDateTime(orderAsignaciones)

                return (
                  <Table.Row key={o.id} _hover={{ bg: "gray.50" }}>
                    <Table.Cell>
                      <Text fontWeight="semibold" whiteSpace="nowrap">
                        {codigo}
                      </Text>
                    </Table.Cell>

                    <Table.Cell>{cuentaNode}</Table.Cell>

                    <Table.Cell>{formatDireccion(o?.direccion)}</Table.Cell>

                    <Table.Cell>
                      {fecha}
                      {hora ? ` · ${hora}` : ""}
                    </Table.Cell>

                    <Table.Cell>
                      <HStack gap={2} wrap="wrap">
                        {serviciosIds.map((sid: string) => (
                          <Tag.Root key={sid} size="sm" variant="subtle">
                            {servicioName(sid)}
                          </Tag.Root>
                        ))}
                      </HStack>
                    </Table.Cell>

                    <Table.Cell>{assignmentDateTime}</Table.Cell>

                    <Table.Cell>
                      <Box
                        px={2}
                        py={1}
                        bg={indicatorColor}
                        border="1px solid"
                        borderColor="gray.300"
                        borderRadius="md"
                        boxShadow="xs"
                        fontSize="xs"
                        fontWeight="semibold"
                        display="inline-block"
                        minW="100px"
                        textAlign="center"
                        title={indicatorLabel}
                      >
                        {indicatorLabel}
                      </Box>
                    </Table.Cell>

                    <Table.Cell textAlign="left">
                      <HStack justify="left" gap={2}>
                        <Button
                          size="sm"
                          variant="subtle"
                          onClick={() =>
                            navigate({
                              to: "/$dominio/planning/orders/$id",
                              params: { dominio: dominio!, id: String(o.id) },
                            })
                          }
                        >
                          <HStack gap={2}>
                            <Icon as={FiEye} />
                            <span>{t("planningOrdersIndex.table.actions.view")}</span>
                          </HStack>
                        </Button>

                        {/* <Button
                          size="sm"
                          onClick={() => {
                            setAssignOrderId(String(o.id))
                            setAssignModalOpen(true)
                          }}
                        >
                          <HStack gap={2}>
                            <Icon as={FiPlusCircle} />
                            <span>{t("planningOrdersIndex.table.actions.execute")}</span>
                          </HStack>
                        </Button> */}
                      </HStack>
                    </Table.Cell>
                  </Table.Row>
                )
              })}
            </Table.Body>
          </Table.Root>

          {(ordenesFiltradas ?? []).length === 0 && (
            <Box p={4}>
              <Text color="gray.600">{t("planningOrdersIndex.table.empty")}</Text>
            </Box>
          )}

          {/* Footer paginación */}
          {count > 0 && (
            <Box borderTopWidth="1px" py={2} bg="white">
              <Box overflowX={{ base: "auto", md: "auto", lg: "visible" }} whiteSpace="nowrap">
                <Flex justifyContent="flex-end" minW="fit-content">
                  <PaginationRoot
                    count={count}
                    pageSize={PER_PAGE}
                    onPageChange={({ page }) => setPage(page)}
                  >
                    <Flex>
                      <PaginationPrevTrigger />
                      <PaginationItems />
                      <PaginationNextTrigger />
                    </Flex>
                  </PaginationRoot>
                </Flex>
              </Box>
            </Box>
          )}

          <AssignmentModal
            isOpen={assignModalOpen}
            onClose={() => {
              setAssignModalOpen(false)
              setAssignOrderId("")
            }}
            orderId={assignOrderId || undefined}
            onSuccess={() => {
              setAssignModalOpen(false)
              setAssignOrderId("")
              refetch()
            }}
          />
        </Box>
      )}
    </Container>
  )
}

export default OrdersListPage
