// src/routes/$dominio/planning/calendar.tsx
import { useMemo, useState, useRef } from "react"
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
} from "@/client"
import { useDominio } from "@/hooks/useDominio"

type UUID = string

moment.locale("es")
const localizer = momentLocalizer(moment)
const DnDCalendar = withDragAndDrop(RBCalendar as any)
const Select = chakra("select")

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
const validacionColors: Record<string, string> = {
  advertencia: "#facc15",
  conflicto: "#ef4444",
  valido: "#10b981",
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
  const border = (a && validacionColors[a.estado_validacion]) ?? "#d1d5db"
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

  // Solo operador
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

  // Mapas ID->Nombre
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
            _zonaLabel: zonaName(String(a.zona_id)),
            _tipoLabel: servicioName(String(a.tipo_servicio_id)),
          },
        }
      })
  }, [asignaciones, zonaFilter, servicioFilter, estadoFilter, zonaName, servicioName])

  // --- NUEVO: índice de eventos por día (YYYY-MM-DD) para la vista Mes ---
  const eventsByDay = useMemo(() => {
    const map = new Map<string, any[]>()
    for (const ev of events) {
      const key = moment(ev.start).format("YYYY-MM-DD")
      const arr = map.get(key)
      if (arr) arr.push(ev)
      else map.set(key, [ev])
    }
    return map
  }, [events])

  // Navegación a crear/editar
  const openCreateAt = (date: Date) => {
    const fecha = moment(date).format("YYYY-MM-DD")
    const hora = moment(date).format("HH:mm")
    navigate({
      to: "/$dominio/planning/new",
      params: { dominio: dominio! },
      search: { fecha, hora },
    })
  }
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

  // Drag & drop / resize
  const onEventDrop = ({ event, start, end }: any) => {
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
    const a: ServicioAsignadoRead = event.resource
    const nuevaDuracion = moment(end).diff(moment(start), "minutes")
    updateMutation.mutate({
      id: String(event.id) as UUID,
      data: { ...a, duracion_total: nuevaDuracion } as any,
    })
  }

  // Tooltip accesible
  const buildTooltip = (ev: any) => {
    const zona = ev?.resource?._zonaLabel ?? ""
    const tipo = ev?.resource?._tipoLabel ?? ev?.title ?? ""
    const hora = moment(ev?.start).format("HH:mm")
    const valid = ev?.resource?.estado_validacion ?? ""
    return `Zona: ${zona}\nTipo: ${tipo}\nHora: ${hora}\nValidación: ${valid}`
  }

  // Estilos por estado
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

  // ---------- Overlay controlado (detalle / ver más) ----------
  const [overlay, setOverlay] = useState<OverlayState>(null)

  const openOverlayFromTarget = (
    e: React.MouseEvent<HTMLElement>,
    items: any[],
    date: Date
  ) => {
    const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
    setOverlay({ rect, date, items })
  }

  const openOverlayFromRect = (rect: DOMRect, items: any[], date: Date) => {
    setOverlay({ rect, date, items })
  }

  const closeOverlay = () => setOverlay(null)

  // RBC pasa (events, date, cell). Tipado “as any” para poder usar la celda.
  const onShowMoreRBC = ((events: any[], date: Date, cell?: HTMLElement) => {
    const rect = cell?.getBoundingClientRect?.()
    if (rect) openOverlayFromRect(rect, events, date)
  }) as unknown as (events: any[], date: Date) => void

  // Semana/Día: item clicable que abre overlay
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
            aria-label="Editar"
            size="xs"
            variant="ghost"
            onClick={(e) => { e.stopPropagation(); openEdit(event) }}
          >
            <FiEdit2 />
          </IconButton>
          <IconButton
            aria-label="Eliminar"
            size="xs"
            variant="ghost"
            onClick={(e) => { e.stopPropagation(); deleteEvent(event) }}
          >
            <FiTrash2 />
          </IconButton>
        </HStack>
      </Flex>
    )
  }

  // Mes: pastilla con hora · servicio + iconos; click abre overlay
  // Mes: pastilla con hora · servicio + iconos; debajo del primer bloque: "Ver todos (N)"
// Mes: pastilla con hora · servicio + iconos; "Ver todos (N)" EN LA MISMA LÍNEA
const MonthEvent = ({ event }: any) => {
  const { bg, border } = colorsFor(event)
  const hora = moment(event.start).format("HH:mm")

  // clave del día y lista de eventos de ese día
  const key = moment(event.start).format("YYYY-MM-DD")
  const items = (eventsByDay.get(key) ?? []) as any[]

  // ¿es el primer bloque cronológico del día?
  const first =
    items.length > 0
      ? items.reduce((min, it) => (moment(it.start).isBefore(min.start) ? it : min), items[0])
      : null
  const isFirstOfDay = first && String(first.id) === String(event.id)
  const total = items.length

  const openAllFromLink = (e: React.MouseEvent<HTMLButtonElement | HTMLSpanElement>) => {
    // No abrir "nueva asignación"
    e.preventDefault()
    e.stopPropagation()
    // Anclamos el overlay al propio enlace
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
      {/* Texto del bloque (truncado) */}
      <Text fontSize="xs" flex="1" lineClamp={1} minW={0}>
        {hora} · {event.title}
      </Text>

      {/* Enlace "Ver todos (N)" SOLO si es el primero del día y hay más de uno.
          Va en la MISMA LÍNEA para no aumentar la altura y evitar cortes por zoom. */}
      {isFirstOfDay && total > 1 && (
  <Button
    onClick={openAllFromLink}
    onMouseDown={(e) => e.stopPropagation()} // evita "Nueva asignación"
    size="2xs"
    variant="plain"        // en Chakra v3
    p={0}
    h="auto"
    minW="unset"
    lineHeight="1"
    ml="1"
    colorPalette="blue"
    _hover={{ textDecoration: "underline" }}
    flexShrink={0}         // que no se esconda al reducir ancho
  >
    Ver todos ({total})
  </Button>
)}

      {/* Iconos */}
      <HStack pl={1} gap={1} flexShrink={0}>
        <IconButton
          aria-label="Editar"
          size="2xs"
          variant="ghost"
          onClick={(e) => { e.stopPropagation(); openEdit(event) }}
        >
          <FiEdit2 />
        </IconButton>
        <IconButton
          aria-label="Eliminar"
          size="2xs"
          variant="ghost"
          onClick={(e) => { e.stopPropagation(); deleteEvent(event) }}
        >
          <FiTrash2 />
        </IconButton>
      </HStack>
    </Flex>
  )
}

  // --- NUEVO: encabezado de día para la vista Mes con enlace "Ver todos" ---
  const DateHeaderWithLink = ({ label, date }: any) => {
    const key = moment(date).format("YYYY-MM-DD")
    const items = eventsByDay.get(key) ?? []
    const count = items.length

    const handleClick = (e: React.MouseEvent<HTMLButtonElement>) => {
      e.preventDefault()
      e.stopPropagation()
      // intenta anclar al contenedor de la celda del mes
      const cell =
        (e.currentTarget.closest(".rbc-date-cell") as HTMLElement) ||
        (e.currentTarget as HTMLElement)
      const rect = cell.getBoundingClientRect()
      openOverlayFromRect(rect, items, date)
    }

    return (
      <Box display="flex" flexDirection="column" alignItems="flex-start" gap={0}>
        <Text as="span">{label}</Text>
        {count > 1 && (
          <Button
            onClick={handleClick}
            size="2xs"
            variant="plain"
            p={0}
            mt={0}
            aria-label={`Ver todos los bloques (${count})`}
            title={`Ver todos los bloques (${count})`}
          >
            Ver todos ({count})
          </Button>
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
    <Container maxW="full" py={6}>
      <Heading size="lg" mb={4}>Calendario de asignaciones</Heading>

      {/* Filtros */}
      <HStack gap={3} wrap="wrap" mb={4}>
        <Select maxW="xs" value={zonaFilter} onChange={(e) => setZonaFilter(e.target.value)}>
          <option value="__all__">Todas las zonas</option>
          {zonas?.map((z: any) => (
            <option key={z.id} value={z.id}>{z.nombre}</option>
          ))}
        </Select>

        <Select maxW="xs" value={servicioFilter} onChange={(e) => setServicioFilter(e.target.value)}>
          <option value="__all__">Todos los servicios</option>
          {servicios?.map((s: any) => (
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

        <Button onClick={() => openCreateAt(new Date())}>Nueva asignación</Button>
      </HStack>

      {/* Leyenda */}
      <Box mb={3}>
        <Text fontWeight="bold" mb={1}>Leyenda</Text>
        <Flex gap={6} flexWrap="wrap">
          {Object.entries(confirmacionColors).map(([k, color]) => (
            <Flex key={k} align="center" gap={2}>
              <Box w="14px" h="14px" bg={color} border="1px solid #ccc" borderRadius="2px" />
              <Text fontSize="sm">Estado: {k}</Text>
            </Flex>
          ))}
          {Object.entries(validacionColors).map(([k, color]) => (
            <Flex key={k} align="center" gap={2}>
              <Box w="14px" h="14px" bg="#fff" border={`2px solid ${color}`} borderRadius="2px" />
              <Text fontSize="sm">Validación: {k}</Text>
            </Flex>
          ))}
        </Flex>
      </Box>

      <DnDCalendar
        culture="es"
        messages={messagesEs as any}
        localizer={localizer}
        events={events}
        startAccessor="start"
        endAccessor="end"
        tooltipAccessor={buildTooltip}
        style={{ height: "74vh" }}
        selectable
        resizable
        popup={false} // usamos nuestro overlay
        views={["month", "week", "day"]}
        step={15}
        timeslots={2}
        components={{
          event: EventComponent,          // Semana / Día
          month: {
            event: MonthEvent,            // Mes: evento
          },
        }}
        eventPropGetter={eventPropGetter}
        onSelectSlot={({ start }) => openCreateAt(start)}
        onEventDrop={onEventDrop}
        onEventResize={onEventResize}
        onShowMore={onShowMoreRBC}       // anclado a la celda de origen
      />

      {/* Overlay anclado (detalle / ver más) */}
      {overlay && (
        <>
          {/* backdrop para cerrar al click fuera */}
          <Box
            position="fixed"
            inset="0"
            zIndex={1600}
            bg="blackAlpha.200"
            onClick={closeOverlay}
          />
          {(() => {
            // Colores del contenedor si hay un único item (se verá “como el bloque”)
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
                              aria-label="Editar"
                              size="xs"
                              variant="subtle"
                              onClick={() => { openEdit(ev); closeOverlay() }}
                            >
                              <FiEdit2 />
                            </IconButton>
                            <IconButton
                              aria-label="Eliminar"
                              size="xs"
                              variant="subtle"
                              colorPalette="red"
                              onClick={() => { deleteEvent(ev); closeOverlay() }}
                            >
                              <FiTrash2 />
                            </IconButton>
                          </HStack>
                        </Flex>
                        <Separator my={2} />
                        <Text fontSize="xs">Zona: {ev.resource?._zonaLabel}</Text>
                        <Text fontSize="xs">Estado validación: {ev.resource?.estado_validacion}</Text>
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
