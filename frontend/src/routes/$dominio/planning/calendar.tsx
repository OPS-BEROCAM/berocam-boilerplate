// src/routes/$dominio/planning/calendar.tsx
import { useMemo, useState, useEffect } from "react"
import {
  Box,
  Button,
  Container,
  Flex,
  Heading,
  HStack,
  IconButton,
  Spinner,
  Text,
  chakra,
  Separator,
  Tag,
} from "@chakra-ui/react"
import useCustomToast from "@/hooks/useCustomToast"
import { FiEdit2, FiTrash2 } from "react-icons/fi"
import { createRoute, useNavigate } from "@tanstack/react-router"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Calendar as RBCalendar,
  momentLocalizer,
  type EventPropGetter,
} from "react-big-calendar"
import withDragAndDrop from "react-big-calendar/lib/addons/dragAndDrop"
import moment from "moment"
import "moment/locale/es"
import "react-big-calendar/lib/css/react-big-calendar.css"
import "react-big-calendar/lib/addons/dragAndDrop/styles.css"

import { DominioLayoutRoute } from "../_layout"
import {
  AsignacionesService,
  ZonasGeograficasService,
  ServiciosService,
  type ServicioAsignadoRead,
  type UserPublic,
  OpenAPI,
} from "@/client"
import { useDominio } from "@/hooks/useDominio"

type UUID = string

// === Locale en ES y lunes como primer día ===
moment.locale("es")
moment.updateLocale("es", {
  week: { dow: 1, doy: 4 },
  weekdaysShort: ["Dom", "Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"],
  weekdaysMin: ["Do", "Lu", "Ma", "Mi", "Ju", "Vi", "Sá"],
})

const localizer = momentLocalizer(moment)
const DnDCalendar = withDragAndDrop(RBCalendar as any)
const Select = chakra("select")
// Flags de activo que pueden venir como true/1/"1"/"true"
const isActive = (v: any) => v === true || v === 1 || v === "1" || v === "true";


const messagesEs = {
  date: "Fecha",
  time: "Hora",
  event: "Evento",
  allDay: "Todo el día",
  week: "Semana",
  work_week: "Semana laboral",
  day: "Día",
  month: "Mes",
  previous: "Anterior",
  next: "Siguiente",
  yesterday: "Ayer",
  tomorrow: "Mañana",
  today: "Hoy",
  agenda: "Agenda",
  noEventsInRange: "No hay eventos en este rango",
  showMore: (total: number) => `+ Ver más (${total})`,
}

// Colores de estado
const confirmacionColors: Record<string, string> = {
  pendiente: "#fef3c7",
  confirmado: "#d1fae5",
  realizado: "#e0e7ff",
}
// const validacionColors: Record<string, string> = {
//   advertencia: "#facc15",
//   conflicto: "#ef4444",
//   valido: "#10b981",
// }

// ---- Tipado local de festivos (misma casuística que en settings/dashboard)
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

// helpers de color por evento
function colorsFor(ev: any) {
  const a: ServicioAsignadoRead | undefined = ev?.resource
  const bg = (a && confirmacionColors[a.estado_confirmacion]) ?? "#f3f4f6"
  const border = "#d1d5db"
  return { bg, border }
}

export const DominioPlanningCalendarRoute = createRoute({
  path: "/planning/calendar",
  getParentRoute: () => DominioLayoutRoute,
  component: PlanningCalendar,
})

function PlanningCalendar() {
  const dominio = useDominio()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const currentUser = qc.getQueryData<UserPublic>(["currentUser"])

  if (currentUser?.role_name?.toLowerCase() !== "operador") {
    return (
      <Container maxW="full" py={10}>
        <Heading size="md" mb={2}>Acceso restringido</Heading>
        <Text>Esta sección es solo para usuarios con rol operador.</Text>
      </Container>
    )
  }

  // Filtros
  const [zonaFilter, setZonaFilter] = useState<string>("__all__")
  const [servicioFilter, setServicioFilter] = useState<string>("__all__")
  const [estadoFilter, setEstadoFilter] = useState<string>("__all__")

  // Datos
  const { data: asignaciones, isLoading, error } = useQuery({
    queryKey: ["asignaciones"],
    queryFn: () => AsignacionesService.asignacionesListarAsignaciones(),
    staleTime: 60_000,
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
  // Sólo activos para el <Select>
  const serviciosActivos = useMemo(
    () => (servicios ?? []).filter((s: any) => isActive((s as any)?.activo)),
    [servicios]
  )

  // Si el usuario tenía seleccionado un servicio que ahora está inactivo, resetea a "Todos"
  useEffect(() => {
    if (
      servicioFilter !== "__all__" &&
      !serviciosActivos.some((s: any) => String(s.id) === servicioFilter)
    ) {
      setServicioFilter("__all__");
    }
  }, [servicioFilter, serviciosActivos]);

  // Mapas ID->obj / nombre
  const zonaById = useMemo(() => {
    const map = new Map<string, any>()
      ; (zonas ?? []).forEach((z: any) => map.set(String(z.id), z))
    return map
  }, [zonas])

  const selectedZona = useMemo(
    () => (zonaFilter !== "__all__" ? zonaById.get(String(zonaFilter)) : null),
    [zonaFilter, zonaById]
  )

  const zonaName = useMemo(() => {
    const map = new Map<string, string>()
    zonas?.forEach((z: any) => map.set(z.id, z.nombre))
    return (id?: string) => (id ? map.get(String(id)) ?? String(id).slice(0, 8) : "")
  }, [zonas])

  const servicioName = useMemo(() => {
    const map = new Map<string, string>()
    servicios?.forEach((s: any) => map.set(s.id, s.nombre))
    return (id?: string) => (id ? map.get(String(id)) ?? String(id).slice(0, 8) : "")
  }, [servicios])

  // === Festivos de la zona seleccionada (misma llamada que en settings/dashboard)
  const { data: festivosZona } = useQuery({
    queryKey: ["festivos-zona", selectedZona?.id],
    enabled: !!selectedZona?.id,
    queryFn: async () => {
      const base = (OpenAPI as any)?.BASE || ""
      const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"
      const url = `${String(base).replace(/\/$/, "")}/festivos/?zona_id=${selectedZona!.id}`
      const resp = await fetch(url, { credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      return (await resp.json()) as Festivo[]
    },
    staleTime: 5 * 60_000,
  })

  // === Helpers horario por fecha (UI, espejo del backend) ===
  const isFestivo = (date: Date) => {
    if (!festivosZona || festivosZona.length === 0) return false
    const ymd = moment(date).format("YYYY-MM-DD")
    const d = date.getDate()
    const m = date.getMonth() + 1
    return festivosZona.some((f) =>
      f?.recurrente
        ? f.dia === d && f.mes === m
        : (f?.fecha ? String(f.fecha).slice(0, 10) : "") === ymd
    )
  }

  function horarioParaFechaUI(date: Date): { abierto: boolean; inicio?: string; fin?: string; motivo?: string } {
    if (!selectedZona) return { abierto: true, inicio: "08:00", fin: "18:00" }
    const z: any = selectedZona
    const dow = moment(date).isoWeekday() // 1..7 (Lunes..Domingo)

    // Festivo
    if (isFestivo(date)) {
      const habil = !!z.festivo_habil
      if (!habil) return { abierto: false, motivo: "Festivo" }
      if (!z.festivo_inicio || !z.festivo_fin) return { abierto: false, motivo: "Festivo" }
      return { abierto: true, inicio: String(z.festivo_inicio).slice(0, 5), fin: String(z.festivo_fin).slice(0, 5), motivo: "Festivo" }
    }

    // Sábado
    if (dow === 6) {
      const habil = !!z.sabado_habil
      if (!habil) return { abierto: false, motivo: "Sábado" }
      if (!z.sabado_inicio || !z.sabado_fin) return { abierto: false, motivo: "Sábado" }
      return { abierto: true, inicio: String(z.sabado_inicio).slice(0, 5), fin: String(z.sabado_fin).slice(0, 5), motivo: "Sábado" }
    }

    // Domingo
    if (dow === 7) {
      const habil = !!z.domingo_habil
      if (!habil) return { abierto: false, motivo: "Domingo" }
      if (!z.domingo_inicio || !z.domingo_fin) return { abierto: false, motivo: "Domingo" }
      return { abierto: true, inicio: String(z.domingo_inicio).slice(0, 5), fin: String(z.domingo_fin).slice(0, 5), motivo: "Domingo" }
    }

    // L-V (jornada normal)
    if (!z.jornada_inicio || !z.jornada_fin) return { abierto: false, motivo: "Jornada no configurada" }
    return { abierto: true, inicio: String(z.jornada_inicio).slice(0, 5), fin: String(z.jornada_fin).slice(0, 5) }
  }

  const isWithinHorario = (date: Date) => {
    const h = horarioParaFechaUI(date)
    if (!h.abierto || !h.inicio || !h.fin) return false
    const t = moment(date).format("HH:mm")
    return t >= h.inicio && t < h.fin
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
      qc.invalidateQueries({ queryKey: ["asignaciones"] })
      showSuccessToast("Asignación actualizada")
    },
    onError: () => {
      showErrorToast("Error actualizando asignación")
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (id: UUID) => AsignacionesService.asignacionesEliminarAsignacion(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["asignaciones"] })
      showSuccessToast("Asignación eliminada")
    },
    onError: () => {
      showErrorToast("Error eliminando asignación")
    },
  })

  // Eventos + filtros
  const events = useMemo(() => {
    if (!asignaciones) return []
    return asignaciones
      .filter((a: ServicioAsignadoRead) => {
        if (zonaFilter !== "__all__" && String(a.zona_id) !== zonaFilter) return false
        if (servicioFilter !== "__all__" && String(a.tipo_servicio_id) !== servicioFilter) return false
        if (estadoFilter !== "__all__" && a.estado_confirmacion !== estadoFilter) return false
        return true
      })
      .map((a: ServicioAsignadoRead) => {
        const start = moment(`${a.fecha}T${a.hora_inicio}`).toDate()
        const end = moment(start).add(a.duracion_total, "minutes").toDate()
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
  }, [asignaciones, zonaFilter, servicioFilter, estadoFilter, zonaName, servicioName])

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

  // Bloqueo de creación sin orden & CTA crear orden
  const blockNoOrder = () =>
    showErrorToast("Crea/selecciona una orden primero. Las asignaciones deben estar ligadas a una orden.")

  const goOrder = (ordenId: string) =>
    navigate({
      to: "/$dominio/planning/orders/$id",
      params: { dominio: dominio!, id: ordenId },
    })

  const openOrderWizard = () =>
    navigate({
      to: "/$dominio/planning/orders/new",
      params: { dominio: dominio! },
      search: { zonaId: "", servicioId: "", opcionId:"", fecha: "", hora: "" },
    })

  const openCreateAt = (_date: Date) => blockNoOrder()

  const openEdit = (event: any) => {
    const fecha = moment(event.start).format("YYYY-MM-DD")
    const hora = moment(event.start).format("HH:mm")
    navigate({
      to: "/$dominio/planning/new",
      params: { dominio: dominio! },
      search: { fecha, hora, asignacionId: String(event.id) },
    })
  }
  const deleteEvent = (event: any) => deleteMutation.mutate(String(event.id))

  // drag & drop / resize con validación de horario/cierre (incluye festivos)
  const onEventDrop = ({ event, start, end }: any) => {
    if (selectedZona) {
      const h = horarioParaFechaUI(start)
      if (!h.abierto) {
        showErrorToast(`Día cerrado en ${selectedZona.nombre}${h.motivo ? ` · ${h.motivo}` : ""}`)
        return
      }
      if (!isWithinHorario(start) || !isWithinHorario(moment(end).subtract(1, "minute").toDate())) {
        showErrorToast(`Fuera de horario (${h.inicio}–${h.fin}) para ${selectedZona.nombre}`)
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
      if (!h.abierto) {
        showErrorToast(`Día cerrado en ${selectedZona.nombre}${h.motivo ? ` · ${h.motivo}` : ""}`)
        return
      }
      if (!isWithinHorario(start) || !isWithinHorario(moment(end).subtract(1, "minute").toDate())) {
        showErrorToast(`Fuera de horario (${h.inicio}–${h.fin}) para ${selectedZona.nombre}`)
        return
      }
    }
    const a: ServicioAsignadoRead = event.resource
    const nuevaDuracion = moment(end).diff(moment(start), "minutes")
    updateMutation.mutate({
      id: String(event.id) as UUID,
      data: { ...a, duracion_total: nuevaDuracion } as any,
    })
  }

  const buildTooltip = (ev: any) => {
    const zona = ev?.resource?._zonaLabel ?? ""
    const tipo = ev?.resource?._tipoLabel ?? ev?.title ?? ""
    const hora = moment(ev?.start).format("HH:mm")
    const estado = ev?.resource?.estado_confirmacion ?? ""
    return `Zona: ${zona}\nTipo: ${tipo}\nHora: ${hora}\nEstado: ${estado}`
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
          <IconButton aria-label="Editar" size="xs" variant="ghost" onClick={(e) => { e.stopPropagation(); openEdit(event) }}>
            <FiEdit2 />
          </IconButton>
          <IconButton aria-label="Eliminar" size="xs" variant="ghost" onClick={(e) => { e.stopPropagation(); deleteEvent(event) }}>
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
            Ver todos ({total})
          </Button>
        )}

        <HStack pl={1} gap={1} flexShrink={0}>
          <IconButton aria-label="Editar" size="2xs" variant="ghost" onClick={(e) => { e.stopPropagation(); openEdit(event) }}>
            <FiEdit2 />
          </IconButton>
          <IconButton aria-label="Eliminar" size="2xs" variant="ghost" onClick={(e) => { e.stopPropagation(); deleteEvent(event) }}>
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
          <Tag.Root size="sm" variant="subtle" colorPalette={h.motivo === "Festivo" ? "red" : "gray"}>
            <Tag.Label>{h.motivo === "Festivo" ? "Festivo" : "Cerrado"}</Tag.Label>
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
        <Heading size="md" mb={2}>Error cargando asignaciones</Heading>
        <Text>{(error as any)?.message ?? "Intenta de nuevo más tarde."}</Text>
      </Container>
    )
  }

  return (
    <Container maxW="full" pb={6}>
      <Heading size="lg" mb={4}>Calendario de asignaciones</Heading>

      {/* Filtros + CTA */}
      <Box mb={3} borderWidth="1px" borderRadius="lg" bg="white">
        <Flex p={3} gap={3} wrap="wrap" align="end" justify="space-between">
          <HStack gap={3} wrap="wrap" >
            <Select maxW="xs" value={zonaFilter} onChange={(e) => setZonaFilter(e.target.value)}>
              <option value="__all__">Todas las zonas</option>
              {zonas?.map((z: any) => (
                <option key={z.id} value={z.id}>{z.nombre}</option>
              ))}
            </Select>

            <Select maxW="xs" value={servicioFilter} onChange={(e) => setServicioFilter(e.target.value)}>
              <option value="__all__">Todos los servicios</option>
              {serviciosActivos?.map((s: any) => (
                <option key={s.id} value={s.id}>{s.nombre}</option>
              ))}
            </Select>

            <Select maxW="xs" value={estadoFilter} onChange={(e) => setEstadoFilter(e.target.value)}>
              <option value="__all__">Todos los estados</option>
              <option value="pendiente">Pendiente</option>
              <option value="confirmado">Confirmado</option>
              <option value="realizado">Realizado</option>
            </Select>

            <Button
              onClick={() => {
                setZonaFilter("__all__")
                setServicioFilter("__all__")
                setEstadoFilter("__all__")
              }}
              variant="subtle"
            >
              Limpiar filtros
            </Button>

            {/* CTA correcto: crear orden */}
            <Button onClick={openOrderWizard}>Crear orden</Button>
          </HStack>
        </Flex>
      </Box>

      <DnDCalendar
        culture="es"
        messages={messagesEs as any}
        localizer={localizer}
        formats={{
          weekdayFormat: (date, culture) => localizer.format(date, "ddd", culture),
        }}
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
        components={{
          event: EventComponent,
          month: { event: MonthEvent, dateHeader: DateHeaderWithLabel as any },
        }}
        eventPropGetter={eventPropGetter}
        // --- Desactivar interacción en días/horas cerrados ---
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
            if (!h.abierto) {
              showErrorToast(`Día cerrado en ${selectedZona.nombre}${h.motivo ? ` · ${h.motivo}` : ""}`)
              return
            }
            if (!isWithinHorario(start)) {
              showErrorToast(`Fuera de horario (${h.inicio}–${h.fin}) para ${selectedZona.nombre}`)
              return
            }
          }
          openCreateAt(start)
        }}
        onEventDrop={onEventDrop}
        onEventResize={onEventResize}
        onShowMore={onShowMoreRBC}
      />

      {/* Overlay anclado */}
      {overlay && (
        <>
          <Box position="fixed" inset="0" zIndex={1600} bg="blackAlpha.200" onClick={closeOverlay} />
          {(() => {
            const single = overlay.items.length === 1 ? overlay.items[0] : null
            const singleColors = single ? colorsFor(single) : { bg: "white", border: "var(--chakra-colors-border, #e5e7eb)" }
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
                  {moment(overlay.date).format("dddd D MMMM").replace(/^\w/, c => c.toUpperCase())}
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
                            <IconButton aria-label="Editar" size="xs" variant="subtle" onClick={() => { openEdit(ev); closeOverlay() }}>
                              <FiEdit2 />
                            </IconButton>
                            <IconButton aria-label="Eliminar" size="xs" variant="subtle" colorPalette="red" onClick={() => { deleteEvent(ev); closeOverlay() }}>
                              <FiTrash2 />
                            </IconButton>
                          </HStack>
                        </Flex>
                        <Separator my={2} />
                        <Text fontSize="xs">Zona: {ev.resource?._zonaLabel}</Text>
                        <Text fontSize="xs">Estado: {ev.resource?.estado_confirmacion}</Text>
                        {ordenId && (
                          <HStack justify="space-between" mt={1}>
                            <Text fontSize="xs">Orden: {ordenCodigo}</Text>
                            <Button
                              size="2xs"
                              variant="subtle"
                              onClick={() => { goOrder(ordenId!); closeOverlay() }}
                            >
                              Ver orden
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
