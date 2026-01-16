// src/routes/$dominio/planning/calendar.tsx
import { useMemo, useState, useEffect } from "react"
import {
  Box,
  Button,
  Container,
  Flex,
  Heading,
  HStack,
  Input,
  Icon,
  Popover,
  IconButton,
  Spinner,
  Text,
  Separator,
  Tag,
  Collapsible,
} from "@chakra-ui/react"

import useCustomToast from "@/hooks/useCustomToast"
import { Checkbox } from "@/components/ui/checkbox"

import {
  FiEdit2,
  FiTrash2,
  FiEye,
  FiEyeOff,
  FiChevronDown,
  FiSearch,
} from "react-icons/fi"
import { createRoute, useNavigate, redirect } from "@tanstack/react-router"
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query"
import {
  Calendar as RBCalendar,
  momentLocalizer,
  type EventPropGetter,
} from "react-big-calendar"
import withDragAndDrop from "react-big-calendar/lib/addons/dragAndDrop"
import moment from "moment-timezone"
import "moment/locale/es"
import "moment/locale/fr"
import "react-big-calendar/lib/css/react-big-calendar.css"
import "react-big-calendar/lib/addons/dragAndDrop/styles.css"

import { DominioLayoutRoute } from "../_layout"
import {
  AsignacionesService,
  OrdenServicioService,
  ZonasGeograficasService,
  ServiciosService,
  type ServicioAsignadoRead,
  type OrdenServicioRead,
  type UserPublic,
  OpenAPI,
} from "@/client"
import { useDominio } from "@/hooks/useDominio"
import { useTranslation } from "react-i18next"
import {
  RouteTemplate,
  isRouteAllowedForRole,
  mapRawRole,
  getHomeRouteForRole,
} from "@/security/rolePermissions"
import { useEmpresa } from "@/hooks/useEmpresa"

type UUID = string

// === Config específica para español (lunes como primer día, etiquetas cortas) ===
moment.updateLocale("es", {
  week: { dow: 1, doy: 4 },
  weekdaysShort: ["Dom", "Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"],
  weekdaysMin: ["Do", "Lu", "Ma", "Mi", "Ju", "Vi", "Sá"],
})

const localizer = momentLocalizer(moment as any)
const DnDCalendar = withDragAndDrop(RBCalendar as any)

// Flags de activo que pueden venir como true/1/"1"/"true"
const isActive = (v: any) => v === true || v === 1 || v === "1" || v === "true"

// Colores de estado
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
  cancelled: "#fee2e2",
} as const

type StatusFilter = keyof typeof dashboardCardColors

// ---- Tipado local de festivos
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

// ---------- Overlay anclado ----------
type OverlayState = {
  rect: DOMRect
  date: Date
  items: any[]
} | null

function clampToViewport(rect: DOMRect, width = 340, height = 220) {
  const pad = 8
  const vw = window.innerWidth
  const vh = window.innerHeight
  const left = Math.min(Math.max(rect.left, pad), vw - width - pad)
  const topPreferred = rect.top + rect.height + 6
  const top =
    topPreferred + height + pad > vh
      ? Math.max(rect.top - height - 6, pad)
      : Math.max(topPreferred, pad)
  return { left, top }
}

export const DominioPlanningCalendarRoute = createRoute({
  path: "/planning/calendar",
  beforeLoad: ({ context, params }) => {
    const qc = context.queryClient
    const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
    const role = mapRawRole(currentUser?.role_name)

    if (!isRouteAllowedForRole(role, RouteTemplate.PLANNING_CALENDAR)) {
      const to = getHomeRouteForRole(role)
      throw redirect({
        to,
        params: { dominio: params.dominio },
        replace: true,
      })
    }
  },
  getParentRoute: () => DominioLayoutRoute,
  component: PlanningCalendar,
})

// Motivos de cierre para poder traducirlos
type HorarioMotivo = "festivo" | "sabado" | "domingo" | "noSchedule"

function MultiSelectFilter({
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

  const toBool = (next: unknown): boolean => {
    if (typeof next === "boolean") return next
    if (typeof next === "string") return next === "true"
    if (next && typeof next === "object" && "checked" in (next as any)) {
      return !!(next as any).checked
    }
    if (next === "indeterminate") return false
    return next === true
  }

  const toggle = (id: string, next?: boolean) => {
    const has = value.includes(id)
    const shouldAdd = next !== undefined ? next : !has
    if (shouldAdd) {
      if (has) return
      onChange([...value, id])
    } else {
      if (!has) return
      onChange(value.filter((v) => v !== id))
    }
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
              <HStack
                gap={1.5}
                flexWrap="nowrap"
                maxW="calc(100% - 18px)"
                css={{ overflow: "hidden" }}
              >
                {value.length === 0 ? (
                  <Text
                    color="gray.500"
                    css={{
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                      display: "block",
                    }}
                  >
                    {placeholder ?? "Selecciona..."}
                  </Text>
                ) : (
                  <Text
                    css={{
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                      display: "block",
                    }}
                    fontSize="sm"
                  >
                    {extra > 0 ? `${firstLabel} +${extra}` : firstLabel}
                  </Text>
                )}
              </HStack>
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

function PlanningCalendar() {
  const { data: empresa } = useEmpresa()
  const dominio = useDominio()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { t, i18n } = useTranslation("$dominio")

  // --- Locale para moment según i18next ---
  const momentLocale = useMemo(() => {
    const lng = i18n.language || "es"
    if (lng.startsWith("es")) return "es"
    if (lng.startsWith("fr")) return "fr"
    return "en"
  }, [i18n.language])

  useEffect(() => {
    moment.locale(momentLocale)
  }, [momentLocale])

  // --- Formats del calendario usando Intl + i18n.language ---
  const calendarFormats = useMemo(() => {
    const weekdayFmt = new Intl.DateTimeFormat(i18n.language, { weekday: "short" })
    const monthHeaderFmt = new Intl.DateTimeFormat(i18n.language, {
      month: "long",
      year: "numeric",
    })
    const dayRangeFmt = new Intl.DateTimeFormat(i18n.language, {
      day: "numeric",
      month: "short",
    })

    return {
      weekdayFormat: (date: Date) => weekdayFmt.format(date),
      monthHeaderFormat: (date: Date) => {
        const raw = monthHeaderFmt.format(date)
        return raw.charAt(0).toUpperCase() + raw.slice(1)
      },
      dayRangeHeaderFormat: ({ start, end }: { start: Date; end: Date }) => {
        const from = dayRangeFmt.format(start)
        const to = dayRangeFmt.format(end)
        return `${from} – ${to}`
      },
    }
  }, [i18n.language])

  // ----------------- FILTROS (multi) -----------------
  type CalFilters = {
    zonaIds: string[]
    servicioIds: string[]
    estados: StatusFilter[]
  }

  const baseFilters = useMemo<CalFilters>(
    () => ({ zonaIds: [], servicioIds: [], estados: [] }),
    [],
  )

  const [filtersOpen, setFiltersOpen] = useState(true)
  const [fDraft, setFDraft] = useState<CalFilters>(baseFilters)
  const [fApplied, setFApplied] = useState<CalFilters>(baseFilters)

  const applyFilters = () =>
    setFApplied({
      zonaIds: [...fDraft.zonaIds].sort(),
      servicioIds: [...fDraft.servicioIds].sort(),
      estados: [...fDraft.estados].sort(),
    })

  const resetFilters = () => {
    setFDraft(baseFilters)
    setFApplied(baseFilters)
  }

  // Base/cred reutilizables
  const base = (OpenAPI as any)?.BASE || ""
  const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"
  const timezone = empresa?.timezone || "UTC"

  // Rango visible del calendario (para pedir solo lo necesario)
  const [visibleRange, setVisibleRange] = useState<{ start: Date; end: Date }>(() => {
    const start = moment.tz(timezone).startOf("month").startOf("week").toDate()
    const end = moment.tz(timezone).endOf("month").endOf("week").toDate()
    return { start, end }
  })

  const ymdRange = useMemo(() => {
    const start = moment.tz(visibleRange.start, timezone).format("YYYY-MM-DD")
    const end = moment.tz(visibleRange.end, timezone).format("YYYY-MM-DD")
    return { start, end }
  }, [visibleRange, timezone])

  const onRangeChange = (range: any) => {
    let start: Date | null = null
    let end: Date | null = null

    if (Array.isArray(range) && range.length) {
      start = range[0]
      end = range[range.length - 1]
    } else if (range?.start && range?.end) {
      start = range.start
      end = range.end
    } else if (range instanceof Date) {
      start = range
      end = range
    }

    if (!start || !end) return
    if (start > end) [start, end] = [end, start]
    setVisibleRange({ start, end })
  }

  // Datos (solo por rango). Multi-filtro se aplica en cliente (mínimo y funciona siempre).
  const {
    data: asignaciones = [],
    isLoading,
    isFetching,
    error,
  } = useQuery<ServicioAsignadoRead[], Error>({
    queryKey: ["asignaciones-calendar", ymdRange.start, ymdRange.end],
    enabled: !!ymdRange.start && !!ymdRange.end,
    queryFn: async () => {
      const params = new URLSearchParams()
      params.set("fecha_desde", ymdRange.start)
      params.set("fecha_hasta", ymdRange.end)

      const url = `${String(base).replace(/\/$/, "")}/asignaciones/?${params.toString()}`
      const resp = await fetch(url, { credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      return (await resp.json()) as ServicioAsignadoRead[]
    },
    staleTime: 30_000,
    placeholderData: keepPreviousData,
  })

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

  const { data: ordenes = [] } = useQuery<OrdenServicioRead[]>({
    queryKey: ["ordenes-calendar"],
    queryFn: () => OrdenServicioService.ordenServicioListarOrdenesServicio(),
    staleTime: 60_000,
  })

  // Sólo activos para el filtro
  const serviciosActivos = useMemo(
    () => (servicios ?? []).filter((s: any) => isActive((s as any)?.activo)),
    [servicios],
  )

  // Si había servicios seleccionados que ya no están activos, los quitamos
  useEffect(() => {
    const active = new Set((serviciosActivos ?? []).map((s: any) => String(s.id)))
    setFDraft((p) => ({ ...p, servicioIds: p.servicioIds.filter((id) => active.has(id)) }))
    setFApplied((p) => ({ ...p, servicioIds: p.servicioIds.filter((id) => active.has(id)) }))
  }, [serviciosActivos])

  // Mapas ID->obj / nombre
  const zonaById = useMemo(() => {
    const map = new Map<string, any>()
    ;(zonas ?? []).forEach((z: any) => map.set(String(z.id), z))
    return map
  }, [zonas])

  // Solo usamos horario/festivos si hay EXACTAMENTE 1 zona seleccionada
  const selectedZona = useMemo(() => {
    if (fApplied.zonaIds.length !== 1) return null
    return zonaById.get(String(fApplied.zonaIds[0])) ?? null
  }, [fApplied.zonaIds, zonaById])

  const zonaName = useMemo(() => {
    const map = new Map<string, string>()
    zonas?.forEach((z: any) => map.set(String(z.id), z.nombre))
    return (id?: string) => (id ? map.get(String(id)) ?? String(id).slice(0, 8) : "")
  }, [zonas])

  const servicioName = useMemo(() => {
    const map = new Map<string, string>()
    servicios?.forEach((s: any) => map.set(String(s.id), s.nombre))
    return (id?: string) => (id ? map.get(String(id)) ?? String(id).slice(0, 8) : "")
  }, [servicios])

  const ordersById = useMemo(() => {
    const map = new Map<string, OrdenServicioRead>()
    ;(ordenes ?? []).forEach((o) => map.set(String(o.id), o))
    return map
  }, [ordenes])

  const resolveEventIndicatorKey = (
    asignacion?: ServicioAsignadoRead | null,
  ): StatusFilter | null => {
    if (!asignacion) return null
    const order = asignacion.orden_id
      ? ordersById.get(String(asignacion.orden_id))
      : null
    const estadoConfirmacion = asignacion.estado_confirmacion

    if (order?.estado === "cancelada") return "cancelled"
    if (estadoConfirmacion === "realizado") return "done"
    if (estadoConfirmacion === "pendiente") return "pending"
    if (estadoConfirmacion === "confirmado") {
      if (!order) return null
      const hasEquipo = Boolean(order?.responsable_recurso_id)
      return hasEquipo ? "withTeam" : "withoutTeam"
    }
    return null
  }

  const indicatorLabel = (key?: StatusFilter | null) =>
    key ? t(`planningDashboard.cards.${key}.title`) : ""

  const eventStatusLabel = (asignacion?: ServicioAsignadoRead | null) =>
    indicatorLabel(resolveEventIndicatorKey(asignacion))

  const colorsFor = (ev: any) => {
    const key = resolveEventIndicatorKey(ev?.resource)
    const bg = key ? dashboardCardColors[key] : "#f3f4f6"
    const border = "#d1d5db"
    return { bg, border }
  }

  // === Festivos de la zona seleccionada
  const { data: festivosZona } = useQuery({
    queryKey: ["festivos-zona", selectedZona?.id],
    enabled: !!selectedZona?.id,
    queryFn: async () => {
      const url = `${String(base).replace(/\/$/, "")}/festivos/?zona_id=${selectedZona!.id}`
      const resp = await fetch(url, { credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      return (await resp.json()) as Festivo[]
    },
    staleTime: 5 * 60_000,
  })

  // === Helpers horario por fecha (UI)
  const isFestivo = (date: Date) => {
    if (!festivosZona || festivosZona.length === 0) return false
    const ymd = moment(date).format("YYYY-MM-DD")
    const d = date.getDate()
    const m = date.getMonth() + 1
    return festivosZona.some((f) =>
      f?.recurrente
        ? Number(f.dia) === d && Number(f.mes) === m
        : (f?.fecha ? String(f.fecha).slice(0, 10) : "") === ymd,
    )
  }

  function horarioParaFechaUI(
    date: Date,
  ): { abierto: boolean; inicio?: string; fin?: string; motivo?: HorarioMotivo } {
    if (!selectedZona) return { abierto: true, inicio: "08:00", fin: "18:00" }
    const z: any = selectedZona
    const dow = moment(date).isoWeekday() // 1..7

    if (isFestivo(date)) {
      const habil = !!z.festivo_habil
      if (!habil) return { abierto: false, motivo: "festivo" }
      if (!z.festivo_inicio || !z.festivo_fin) return { abierto: false, motivo: "festivo" }
      return {
        abierto: true,
        inicio: String(z.festivo_inicio).slice(0, 5),
        fin: String(z.festivo_fin).slice(0, 5),
        motivo: "festivo",
      }
    }

    if (dow === 6) {
      const habil = !!z.sabado_habil
      if (!habil) return { abierto: false, motivo: "sabado" }
      if (!z.sabado_inicio || !z.sabado_fin) return { abierto: false, motivo: "sabado" }
      return {
        abierto: true,
        inicio: String(z.sabado_inicio).slice(0, 5),
        fin: String(z.sabado_fin).slice(0, 5),
        motivo: "sabado",
      }
    }

    if (dow === 7) {
      const habil = !!z.domingo_habil
      if (!habil) return { abierto: false, motivo: "domingo" }
      if (!z.domingo_inicio || !z.domingo_fin) return { abierto: false, motivo: "domingo" }
      return {
        abierto: true,
        inicio: String(z.domingo_inicio).slice(0, 5),
        fin: String(z.domingo_fin).slice(0, 5),
        motivo: "domingo",
      }
    }

    if (!z.jornada_inicio || !z.jornada_fin) return { abierto: false, motivo: "noSchedule" }
    return {
      abierto: true,
      inicio: String(z.jornada_inicio).slice(0, 5),
      fin: String(z.jornada_fin).slice(0, 5),
    }
  }

  const isWithinHorario = (date: Date) => {
    const h = horarioParaFechaUI(date)
    if (!h.abierto || !h.inicio || !h.fin) return false
    const tStr = moment(date).format("HH:mm")
    return tStr >= h.inicio && tStr < h.fin
  }

  // Mutaciones
  const updateMutation = useMutation({
    mutationFn: (payload: { id: UUID; data: ServicioAsignadoRead }) =>
      AsignacionesService.asignacionesActualizarAsignacion(payload.id, {
        zona_id: payload.data.zona_id,
        tipo_servicio_id: payload.data.tipo_servicio_id,
        fecha: payload.data.fecha,
        hora_inicio: payload.data.hora_inicio,
        duracion_total: payload.data.duracion_total,
        estado_validacion: payload.data.estado_validacion,
        estado_confirmacion: payload.data.estado_confirmacion,
        orden_id: payload.data.orden_id,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["asignaciones-calendar"] })
      showSuccessToast(t("planningCalendar.toasts.updateSuccess"))
    },
    onError: () => showErrorToast(t("planningCalendar.toasts.updateError")),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: UUID) => AsignacionesService.asignacionesEliminarAsignacion(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["asignaciones-calendar"] })
      showSuccessToast(t("planningCalendar.toasts.deleteSuccess"))
    },
    onError: () => showErrorToast(t("planningCalendar.toasts.deleteError")),
  })

  // Eventos (multi filtro en cliente)
  const events = useMemo(() => {
    return (asignaciones ?? [])
      .filter((a: ServicioAsignadoRead) => {
        if (fApplied.zonaIds.length && !fApplied.zonaIds.includes(String(a.zona_id))) return false
        if (fApplied.servicioIds.length && !fApplied.servicioIds.includes(String(a.tipo_servicio_id))) return false
        if (fApplied.estados.length) {
          const key = resolveEventIndicatorKey(a)
          if (!key || !fApplied.estados.includes(key)) return false
        }
        return true
      })
      .map((a: ServicioAsignadoRead) => {
        // Usa fecha/hora declaradas en la asignación; si faltan, cae a start_utc
        const fecha = (a as any).fecha_inicio ?? (a as any).fecha
        const hora = (a as any).hora ?? (a as any).hora_inicio
        const horaStr = hora ? String(hora).slice(0, 8) : ""
        const baseIso = fecha && horaStr ? `${fecha}T${horaStr}` : null
        const startUtc = (a as any).start_utc ?? (a as any).startUtc
        const startMoment =
          baseIso && moment(baseIso, moment.ISO_8601, true).isValid()
            ? moment(baseIso)
            : startUtc && moment.utc(startUtc).isValid()
              ? moment.utc(startUtc)
              : moment()
        const start = startMoment.toDate()
        const end = startMoment.clone().add(a.duracion_total, "minutes").toDate()
        return {
          id: a.id as unknown as UUID,
          title: servicioName(String(a.tipo_servicio_id)),
          start,
          end,
          resource: {
            ...a,
            _ordenId: (a as any).orden_id,
            _ordenCodigo: (a as any).orden_codigo,
            _zonaLabel: zonaName(String(a.zona_id)),
            _tipoLabel: servicioName(String(a.tipo_servicio_id)),
          },
        }
      })
  }, [
    asignaciones,
    fApplied.zonaIds,
    fApplied.servicioIds,
    fApplied.estados,
    zonaName,
    servicioName,
    ordersById,
  ])

  // --- índice por día para vista Mes ---
  const eventsByDay = useMemo(() => {
    const map = new Map<string, any[]>()
    for (const ev of events) {
      const key = moment(ev.start).format("YYYY-MM-DD")
      const prev = map.get(key)
      map.set(key, prev ? [...prev, ev] : [ev])
    }
    return map
  }, [events])

  const blockNoOrder = () => showErrorToast(t("planningCalendar.toasts.blockedNoOrder"))

  const goOrder = (ordenId: string) =>
    navigate({
      to: "/$dominio/planning/orders/$id",
      params: { dominio: dominio!, id: ordenId },
    })


  const openCreateAt = (_date: Date) => blockNoOrder()

  const openEdit = (event: any) => {
    const fechaRaw = (event?.resource as any)?.fecha_inicio ?? (event?.resource as any)?.fecha
    const horaRaw = (event?.resource as any)?.hora ?? (event?.resource as any)?.hora_inicio
    const fecha = fechaRaw ? String(fechaRaw).slice(0, 10) : moment(event.start).format("YYYY-MM-DD")
    const hora = horaRaw ? String(horaRaw).slice(0, 5) : moment(event.start).format("HH:mm")
    navigate({
      to: "/$dominio/planning/new",
      params: { dominio: dominio! },
      search: { fecha, hora, asignacionId: String(event.id) },
    })
  }

  const deleteEvent = (event: any) => deleteMutation.mutate(String(event.id))

  // rbc messages traducidos
  const messages = useMemo(
    () => ({
      date: t("planningCalendar.rbc.date"),
      time: t("planningCalendar.rbc.time"),
      event: t("planningCalendar.rbc.event"),
      allDay: t("planningCalendar.rbc.allDay"),
      week: t("planningCalendar.rbc.week"),
      work_week: t("planningCalendar.rbc.workWeek"),
      day: t("planningCalendar.rbc.day"),
      month: t("planningCalendar.rbc.month"),
      previous: t("planningCalendar.rbc.previous"),
      next: t("planningCalendar.rbc.next"),
      yesterday: t("planningCalendar.rbc.yesterday"),
      tomorrow: t("planningCalendar.rbc.tomorrow"),
      today: t("planningCalendar.rbc.today"),
      agenda: t("planningCalendar.rbc.agenda"),
      noEventsInRange: t("planningCalendar.rbc.noEventsInRange"),
      showMore: (total: number) => t("planningCalendar.rbc.showMore", { total }),
    }),
    [t],
  )

  const reasonLabel = (motivo?: HorarioMotivo) =>
    motivo ? t(`planningCalendar.reasons.${motivo}`) : ""

  const onEventDrop = ({ event, start, end }: any) => {
    if (selectedZona) {
      const h = horarioParaFechaUI(start)
      const rLabel = reasonLabel(h.motivo)
      const reasonSuffix = rLabel ? ` · ${rLabel}` : ""
      if (!h.abierto) {
        showErrorToast(
          t("planningCalendar.toasts.errors.dayClosed", { zone: selectedZona.nombre, reasonSuffix }),
        )
        return
      }
      if (!isWithinHorario(start) || !isWithinHorario(moment(end).subtract(1, "minute").toDate())) {
        showErrorToast(
          t("planningCalendar.toasts.errors.outOfSchedule", {
            start: h.inicio,
            end: h.fin,
            zone: selectedZona.nombre,
          }),
        )
        return
      }
    }
    const a: ServicioAsignadoRead = event.resource
    const nuevaFecha = moment(start).format("YYYY-MM-DD")
    const nuevaHora = moment(start).format("HH:mm:ss")
    const nuevaDuracion = moment(end).diff(moment(start), "minutes")
    updateMutation.mutate({
      id: String(event.id) as UUID,
      data: { ...a, fecha: nuevaFecha as any, hora_inicio: nuevaHora as any, duracion_total: nuevaDuracion } as any,
    })
  }

  const onEventResize = ({ event, start, end }: any) => {
    if (selectedZona) {
      const h = horarioParaFechaUI(start)
      const rLabel = reasonLabel(h.motivo)
      const reasonSuffix = rLabel ? ` · ${rLabel}` : ""
      if (!h.abierto) {
        showErrorToast(
          t("planningCalendar.toasts.errors.dayClosed", { zone: selectedZona.nombre, reasonSuffix }),
        )
        return
      }
      if (!isWithinHorario(start) || !isWithinHorario(moment(end).subtract(1, "minute").toDate())) {
        showErrorToast(
          t("planningCalendar.toasts.errors.outOfSchedule", {
            start: h.inicio,
            end: h.fin,
            zone: selectedZona.nombre,
          }),
        )
        return
      }
    }
    const a: ServicioAsignadoRead = event.resource
    const nuevaDuracion = moment(end).diff(moment(start), "minutes")
    updateMutation.mutate({ id: String(event.id) as UUID, data: { ...a, duracion_total: nuevaDuracion } as any })
  }

  const buildTooltip = (ev: any) => {
    const zona = ev?.resource?._zonaLabel ?? ""
    const tipo = ev?.resource?._tipoLabel ?? ev?.title ?? ""
    const hora = moment(ev?.start).format("HH:mm")
    const estado = eventStatusLabel(ev?.resource)
    return (
      `${t("planningCalendar.tooltip.zone")}: ${zona}\n` +
      `${t("planningCalendar.tooltip.type")}: ${tipo}\n` +
      `${t("planningCalendar.tooltip.time")}: ${hora}\n` +
      `${t("planningCalendar.tooltip.status")}: ${estado}`
    )
  }

  const eventPropGetter: EventPropGetter<any> = (event) => {
    const { bg, border } = colorsFor(event)
    return {
      style: {
        backgroundColor: bg,
        border: `2px solid ${border}`,
        borderRadius: "6px",
        opacity: 0.95,
        color: "#111827",
        fontWeight: 600,
        display: "block",
        padding: "2px 4px",
      },
      title: buildTooltip(event),
    }
  }

  // ---------- Overlay controlado ----------
  const [overlay, setOverlay] = useState<OverlayState>(null)
  const openOverlayFromTarget = (e: React.MouseEvent<HTMLElement>, items: any[], date: Date) => {
    const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
    setOverlay({ rect, date, items })
  }
  const openOverlayFromRect = (rect: DOMRect, items: any[], date: Date) => setOverlay({ rect, date, items })
  const closeOverlay = () => setOverlay(null)
  const onShowMoreRBC = ((events: any[], date: Date, cell?: HTMLElement) => {
    const rect = cell?.getBoundingClientRect?.()
    if (rect) openOverlayFromRect(rect, events, date)
  }) as unknown as (events: any[], date: Date) => void

  const EventComponent = ({ event }: any) => {
    const hora = moment(event.start).format("HH:mm")
    return (
      <Flex
        align="center"
        justify="space-between"
        gap={2}
        w="100%"
        cursor="pointer"
        onClick={(e) => openOverlayFromTarget(e, [event], event.start)}
        title={buildTooltip(event)}
      >
        <Text fontSize="xs" lineClamp={2} wordBreak="break-word">
          {hora} · {event.title}
        </Text>
        <HStack gap={1}>
          <IconButton
            aria-label={t("planningCalendar.aria.edit")}
            size="xs"
            variant="ghost"
            onClick={(e) => {
              e.stopPropagation()
              openEdit(event)
            }}
          >
            <FiEdit2 />
          </IconButton>
          <IconButton
            aria-label={t("planningCalendar.aria.delete")}
            size="xs"
            variant="ghost"
            onClick={(e) => {
              e.stopPropagation()
              deleteEvent(event)
            }}
          >
            <FiTrash2 />
          </IconButton>
        </HStack>
      </Flex>
    )
  }

  const MonthEvent = ({ event }: any) => {
    const { bg, border } = colorsFor(event)
    const hora = moment(event.start).format("HH:mm")
    const key = moment(event.start).format("YYYY-MM-DD")
    const items = (eventsByDay.get(key) ?? []) as any[]
    const first =
      items.length > 0
        ? items.reduce((min, it) => (moment(it.start).isBefore(min.start) ? it : min), items[0])
        : null
    const isFirstOfDay = first && String(first.id) === String(event.id)
    const total = items.length

    const openAllFromLink = (e: React.MouseEvent<HTMLButtonElement | HTMLSpanElement>) => {
      e.preventDefault()
      e.stopPropagation()
      openOverlayFromTarget(e as any, items, event.start)
    }

    return (
      <Flex
        px="6px"
        py="2px"
        borderRadius="4px"
        border={`1px solid ${border}`}
        bg={bg}
        gap={1}
        align="center"
        minW={0}
        cursor="pointer"
        onClick={(e) => openOverlayFromTarget(e, [event], event.start)}
        title={buildTooltip(event)}
      >
        <Text fontSize="xs" flex="1" lineClamp={1} minW={0}>
          {hora} · {event.title}
        </Text>

        {isFirstOfDay && total > 1 && (
          <Button
            onClick={openAllFromLink}
            onMouseDown={(e) => e.stopPropagation()}
            size="2xs"
            variant="plain"
            p={0}
            h="auto"
            minW="unset"
            lineHeight="1"
            ml="1"
            colorPalette="blue"
            _hover={{ textDecoration: "underline" }}
            flexShrink={0}
          >
            {t("planningCalendar.rbc.showMore", { total })}
          </Button>
        )}

        <HStack pl={1} gap={1} flexShrink={0}>
          <IconButton
            aria-label={t("planningCalendar.aria.edit")}
            size="2xs"
            variant="ghost"
            onClick={(e) => {
              e.stopPropagation()
              openEdit(event)
            }}
          >
            <FiEdit2 />
          </IconButton>
          <IconButton
            aria-label={t("planningCalendar.aria.delete")}
            size="2xs"
            variant="ghost"
            onClick={(e) => {
              e.stopPropagation()
              deleteEvent(event)
            }}
          >
            <FiTrash2 />
          </IconButton>
        </HStack>
      </Flex>
    )
  }

  // Cabecera del día en vista mes con etiqueta “Cerrado/Festivo”
  const DateHeaderWithLabel = ({ label, date }: { label: string; date: Date }) => {
    const h = selectedZona ? horarioParaFechaUI(date) : { abierto: true }
    const cerr = selectedZona && !h.abierto
    return (
      <Box display="flex" flexDirection="column" alignItems="flex-start" gap={1}>
        <Text as="span">{label}</Text>
        {cerr && (
          <Tag.Root size="sm" variant="subtle" colorPalette={h.motivo === "festivo" ? "red" : "gray"}>
            <Tag.Label>
              {h.motivo === "festivo"
                ? t("planningCalendar.labels.holidayTag")
                : t("planningCalendar.labels.closedTag")}
            </Tag.Label>
          </Tag.Root>
        )}
      </Box>
    )
  }

  if (isLoading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" h="70vh">
        <Spinner size="lg" />
      </Box>
    )
  }

  if (error) {
    return (
      <Container maxW="full" py={10}>
        <Heading size="md" mb={2}>
          {t("planningCalendar.toasts.errors.loadErrorTitle")}
        </Heading>
        <Text>
          {(error as any)?.message ?? t("planningCalendar.toasts.errors.loadErrorDescription")}
        </Text>
      </Container>
    )
  }

  return (
    <Container maxW="full" pb={6}>
      <Flex align="center" justify="space-between" mb={4} gap={3} wrap="wrap">
        <Heading size="lg">
          {t("planningCalendar.title")}
          {isFetching && <Spinner size="sm" ml={3} />}
        </Heading>
      </Flex>

      {/* Filtros + CTA */}
      <Box
        mb={4}
        borderWidth="1px"
        borderRadius="lg"
        borderColor="gray.200"
        bg="white"
        boxShadow="sm"
        overflow="hidden"
      >
        <Flex
          align="center"
          justify="space-between"
          gap={3}
          px={4}
          py={3}
          bg="gray.50"
          borderBottomWidth="1px"
          borderBottomColor="gray.200"
          wrap="wrap"
        >
          <Tag.Root size="sm" variant="subtle" colorPalette="gray">
            <Tag.Label>
              {t("planningCalendar.rangeSummary", {
                start: ymdRange.start,
                end: ymdRange.end,
                defaultValue: `Rango ${ymdRange.start} – ${ymdRange.end}`,
              })}
            </Tag.Label>
          </Tag.Root>

          <Button size="sm" variant="outline" onClick={() => setFiltersOpen((v) => !v)}>
            <HStack gap={2}>
              <Icon as={filtersOpen ? FiEyeOff : FiEye} />
              <span>
                {filtersOpen
                  ? t("planningCalendar.filters.hide", { defaultValue: "Ocultar filtros" })
                  : t("planningCalendar.filters.show", { defaultValue: "Mostrar filtros" })}
              </span>
            </HStack>
          </Button>
        </Flex>

        <Box px={4} py={3}>

          {(() => {
            const zoneOptions = (zonas ?? []).map((z: any) => ({ id: String(z.id), descripcion: z.nombre }))
            const serviceOptions = (serviciosActivos ?? []).map((s: any) => ({ id: String(s.id), descripcion: s.nombre }))
            const statusOptions = [
              { id: "pending", descripcion: t("planningDashboard.cards.pending.title") },
              { id: "withTeam", descripcion: t("planningDashboard.cards.withTeam.title") },
              { id: "withoutTeam", descripcion: t("planningDashboard.cards.withoutTeam.title") },
              { id: "done", descripcion: t("planningDashboard.cards.done.title") },
              { id: "cancelled", descripcion: t("planningDashboard.cards.cancelled.title") },
            ]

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
                        <MultiSelectFilter
                          label={t("planningCalendar.filters.zone.label", { defaultValue: "Zona" })}
                          placeholder={t("planningCalendar.filters.zone.all")}
                          options={zoneOptions}
                          value={fDraft.zonaIds}
                          // ✅ FIX: era zonaId (mal). Tiene que ser zonaIds (array)
                          onChange={(vals) => setFDraft((p) => ({ ...p, zonaIds: vals }))}
                          minW="240px"
                          {...commonSelect}
                        />

                        <MultiSelectFilter
                          label={t("planningCalendar.filters.service.label", { defaultValue: "Tipo de servicio" })}
                          placeholder={t("planningCalendar.filters.service.all")}
                          options={serviceOptions}
                          value={fDraft.servicioIds}
                          onChange={(vals) => setFDraft((p) => ({ ...p, servicioIds: vals }))}
                          minW="260px"
                          {...commonSelect}
                        />

                        <MultiSelectFilter
                          label={t("planningCalendar.filters.status.label", { defaultValue: "Estado" })}
                          placeholder={t("planningCalendar.filters.status.all")}
                          options={statusOptions}
                          value={fDraft.estados}
                          onChange={(vals) =>
                            setFDraft((p) => ({ ...p, estados: vals as StatusFilter[] }))
                          }
                          minW="220px"
                          {...commonSelect}
                        />

                        <HStack gap={2} align="center" justify="flex-end">
                          <Button size="sm" variant="solid" onClick={applyFilters}>
                            {t("planningCalendar.filters.search", { defaultValue: "Buscar" })}
                          </Button>

                          <Button variant="subtle" onClick={resetFilters} gap={1}>
                            <FiTrash2 />
                            {t("planningCalendar.filters.clear")}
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
                        <MultiSelectFilter
                          label={t("planningCalendar.filters.zone.label", { defaultValue: "Zona" })}
                          placeholder={t("planningCalendar.filters.zone.all")}
                          options={zoneOptions}
                          value={fDraft.zonaIds}
                          onChange={(vals) => setFDraft((p) => ({ ...p, zonaIds: vals }))}
                          minW="unset"
                          {...commonSelect}
                        />

                        <MultiSelectFilter
                          label={t("planningCalendar.filters.service.label", { defaultValue: "Tipo de servicio" })}
                          placeholder={t("planningCalendar.filters.service.all")}
                          options={serviceOptions}
                          value={fDraft.servicioIds}
                          onChange={(vals) => setFDraft((p) => ({ ...p, servicioIds: vals }))}
                          minW="unset"
                          {...commonSelect}
                        />

                        <MultiSelectFilter
                          label={t("planningCalendar.filters.status.label", { defaultValue: "Estado" })}
                          placeholder={t("planningCalendar.filters.status.all")}
                          options={statusOptions}
                          value={fDraft.estados}
                          onChange={(vals) =>
                            setFDraft((p) => ({ ...p, estados: vals as StatusFilter[] }))
                          }
                          minW="unset"
                          {...commonSelect}
                        />

                        <HStack gap={3} align="center" justify="flex-start">
                          <Button size="sm" variant="solid" onClick={applyFilters}>
                            {t("planningCalendar.filters.search", { defaultValue: "Buscar" })}
                          </Button>
                          <Button size="sm" variant="ghost" onClick={resetFilters}>
                            {t("planningCalendar.filters.clear")}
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

      <Box
        borderWidth="1px"
        borderRadius="lg"
        borderColor="gray.200"
        bg="white"
        boxShadow="sm"
        overflow="hidden"
        css={{
          ".rbc-toolbar": {
            padding: "10px 12px",
            marginBottom: "0",
            borderBottom: "1px solid #e5e7eb",
            background: "#f8fafc",
          },
          ".rbc-toolbar button": {
            borderRadius: "6px",
            borderColor: "#d1d5db",
            padding: "4px 10px",
          },
          ".rbc-toolbar button.rbc-active": {
            background: "#e0f2fe",
            borderColor: "#93c5fd",
            color: "#0f172a",
          },
          ".rbc-time-view, .rbc-month-view": { border: "0" },
          ".rbc-time-header, .rbc-time-content": { borderTop: "0" },
          ".rbc-header": { padding: "6px 4px", fontWeight: 600, color: "#475569" },
          ".rbc-off-range-bg": { backgroundColor: "#f8fafc" },
          ".rbc-today": { backgroundColor: "#eff6ff" },
        }}
      >
        <DnDCalendar
          culture={momentLocale}
          messages={messages as any}
          localizer={localizer}
          formats={calendarFormats}
          events={events}
          startAccessor="start"
          endAccessor="end"
          tooltipAccessor={buildTooltip}
          style={{ height: "74vh" }}
          selectable
          resizable
          popup={false}
          views={["month", "week", "day"]}
          step={15}
          timeslots={2}
          onRangeChange={onRangeChange}
          components={{
            event: EventComponent,
            month: {
              event: MonthEvent,
              dateHeader: DateHeaderWithLabel as any,
            },
          }}
          eventPropGetter={eventPropGetter}
          dayPropGetter={(date) => {
            if (!selectedZona) return {}
            const h = horarioParaFechaUI(date)
            if (!h.abierto) {
              return {
                className: "rbc-day-closed",
                style: { backgroundColor: "#f8fafc", opacity: 0.9 },
              }
            }
            return {}
          }}
          slotPropGetter={(date) => {
            if (!selectedZona) return {}
            const h = horarioParaFechaUI(date)
            if (!h.abierto || !isWithinHorario(date)) {
              return {
                style: {
                  background:
                    "repeating-linear-gradient(45deg, #fff, #fff 6px, #f1f5f9 6px, #f1f5f9 12px)",
                  pointerEvents: "none",
                },
              }
            }
            return {}
          }}
          onSelectSlot={({ start }) => {
            if (selectedZona) {
              const h = horarioParaFechaUI(start)
              const rLabel = reasonLabel(h.motivo)
              const reasonSuffix = rLabel ? ` · ${rLabel}` : ""
              if (!h.abierto) {
                showErrorToast(
                  t("planningCalendar.toasts.errors.dayClosed", {
                    zone: selectedZona.nombre,
                    reasonSuffix,
                  }),
                )
                return
              }
              if (!isWithinHorario(start)) {
                showErrorToast(
                  t("planningCalendar.toasts.errors.outOfSchedule", {
                    start: h.inicio,
                    end: h.fin,
                    zone: selectedZona.nombre,
                  }),
                )
                return
              }
            }
            openCreateAt(start)
          }}
          onEventDrop={onEventDrop}
          onEventResize={onEventResize}
          onShowMore={onShowMoreRBC}
        />
      </Box>

      {/* Overlay anclado */}
      {overlay && (
        <>
          <Box position="fixed" inset="0" zIndex={1600} bg="blackAlpha.200" onClick={closeOverlay} />
          {(() => {
            const single = overlay.items.length === 1 ? overlay.items[0] : null
            const singleColors = single
              ? colorsFor(single)
              : { bg: "white", border: "var(--chakra-colors-border, #e5e7eb)" }
            const height = Math.min(56 + overlay.items.length * 64, 480)
            const { left, top } = clampToViewport(overlay.rect, 340, height)
            return (
              <Box
                position="fixed"
                left={`${left}px`}
                top={`${top}px`}
                zIndex={1601}
                w="340px"
                bg={single ? singleColors.bg : "white"}
                borderWidth="1px"
                borderColor={single ? singleColors.border : "var(--chakra-colors-border, #e5e7eb)"}
                borderRadius="md"
                boxShadow="lg"
                onClick={(e) => e.stopPropagation()}
              >
                <Box
                  px={3}
                  py={2}
                  fontWeight="bold"
                  borderBottomWidth="1px"
                  borderBottomColor={single ? singleColors.border : "var(--chakra-colors-border, #e5e7eb)"}
                  bg={single ? singleColors.bg : "white"}
                >
                  {new Intl.DateTimeFormat(i18n.language, {
                    weekday: "long",
                    day: "numeric",
                    month: "long",
                  }).format(overlay.date)}
                </Box>

                <Box p={2} maxH={"60vh"} overflowY={"auto"} overscrollBehavior={"contain"}>
                  {overlay.items.map((ev: any) => {
                    const hora = moment(ev.start).format("HH:mm")
                    const { bg, border } = colorsFor(ev)
                    const ordenId = ev?.resource?._ordenId ? String(ev.resource._ordenId) : null
                    const ordenCodigo = ev?.resource?._ordenCodigo ? String(ev.resource._ordenCodigo) : null
                    return (
                      <Box
                        key={String(ev.id)}
                        borderWidth="1px"
                        borderColor={border}
                        bg={bg}
                        borderRadius="md"
                        p={2}
                        mb={2}
                        _last={{ mb: 0 }}
                      >
                        <Flex align="center" justify="space-between" gap={3}>
                          <Text fontSize="sm" lineClamp={2} wordBreak="break-word">
                            <b>{hora}</b> · {ev.title}
                          </Text>
                          <HStack gap={1}>
                            <IconButton
                              aria-label={t("planningCalendar.aria.edit")}
                              size="xs"
                              variant="subtle"
                              onClick={() => {
                                openEdit(ev)
                                closeOverlay()
                              }}
                            >
                              <FiEdit2 />
                            </IconButton>
                            <IconButton
                              aria-label={t("planningCalendar.aria.delete")}
                              size="xs"
                              variant="subtle"
                              colorPalette="red"
                              onClick={() => {
                                deleteEvent(ev)
                                closeOverlay()
                              }}
                            >
                              <FiTrash2 />
                            </IconButton>
                          </HStack>
                        </Flex>

                        <Separator my={2} />
                        <Text fontSize="xs">
                          {t("planningCalendar.overlay.zone")}: {ev.resource?._zonaLabel}
                        </Text>
                        <Text fontSize="xs">
                          {t("planningCalendar.overlay.status")}:{" "}
                          {eventStatusLabel(ev.resource) || "-"}
                        </Text>

                        {ordenId && (
                          <HStack justify="space-between" mt={1}>
                            <Text fontSize="xs">
                              {t("planningCalendar.overlay.order")}: {ordenCodigo}
                            </Text>
                            <Button
                              size="2xs"
                              variant="subtle"
                              onClick={() => {
                                goOrder(ordenId!)
                                closeOverlay()
                              }}
                            >
                              {t("planningCalendar.overlay.viewOrder")}
                            </Button>
                          </HStack>
                        )}
                      </Box>
                    )
                  })}
                </Box>
              </Box>
            )
          })()}
        </>
      )}
    </Container>
  )
}

export default PlanningCalendar
