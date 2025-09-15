// =============================
// src/routes/$dominio/planning/orders/$id.tsx
// Detalle de una Orden: cabecera + servicios (CRUD) + asignación
// AUTO: al confirmar la orden, confirmar la PRIMERA asignación vinculada
// =============================

import { createRoute, useNavigate } from "@tanstack/react-router"
import { DominioLayoutRoute } from "../../_layout"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Box, Button, Container, Heading, HStack, Spinner, Text,
  Table, Tag, Input, VStack, Flex, chakra, Dialog, Tabs
} from "@chakra-ui/react"
import {
  OrdenServicioService,
  DetalleOrdenServicioService,
  ServiciosService,
  AsignacionesService,
  ZonasGeograficasService,
  ServicioAsignadoUpdate,
  EstadoConfirmacion
} from "@/client"
import { useState, useMemo } from "react"
import { useDominio } from "@/hooks/useDominio"
import useCustomToast from "@/hooks/useCustomToast"

const CSelect = chakra("select")
type UUID = string

export const DominioPlanningOrderDetailRoute = createRoute({
  path: "/planning/orders/$id",
  getParentRoute: () => DominioLayoutRoute,
  component: OrderDetailPage,
})

const money = (n?: number) =>
  typeof n === "number" && isFinite(n)
    ? n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : "0.00"

const calcTotal = (cantidad: number, unit: number) =>
  Number.isFinite(cantidad) && Number.isFinite(unit) ? +(cantidad * unit).toFixed(2) : 0

// === helpers de color y formateo (como en dashboard) ===
const confirmacionColors: Record<string, string> = {
  pendiente: "#fef3c7",   // ámbar claro
  confirmado: "#d1fae5",  // verde claro
  realizado: "#e0e7ff",   // índigo claro
}

const orderEstadoColors: Record<string, string> = {
  pendiente: "#fef3c7",
  confirmada: "#d1fae5",
  reagendada: "#e0e7ff",
  cancelada: "#fee2e2",
  finalizada: "#c7d2fe",
}

const capitalize = (s?: string) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "")

function Panel({
  title,
  right,
  children,
}: {
  title: string | React.ReactNode
  right?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden" flex="1 1 0">
      <Box px={4} py={3} borderBottomWidth="1px">
        <HStack justify="space-between">
          {typeof title === "string" ? <Heading size="md">{title}</Heading> : title}
          {right}
        </HStack>
      </Box>
      <Box p={4}>{children}</Box>
    </Box>
  )
}

function OrderDetailPage() {
  const { id } = DominioPlanningOrderDetailRoute.useParams()
  const navigate = useNavigate()
  const dominioVal = useDominio()
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  // === Catálogo de zonas -> helper para mostrar nombre en vez de UUID
  const { data: zonas = [] } = useQuery({
    queryKey: ["zonas"],
    queryFn: () => ZonasGeograficasService.zonasGeograficasListarZonas(),
    staleTime: 5 * 60_000,
  })

  const zonaNombre = useMemo(() => {
    const m = new Map<string, string>()
      ; (zonas ?? []).forEach((z: any) => m.set(String(z.id), z.nombre))
    return (id?: any) => {
      const key = String(id ?? "")
      if (!key) return "—"
      return m.get(key) ?? key.slice(0, 6)
    }
  }, [zonas])

  // Catálogo de servicios
  const { data: servicios } = useQuery({
    queryKey: ["servicios"],
    queryFn: () => ServiciosService.serviciosListarServicios(),
    staleTime: 5 * 60_000,
  })

  const isActive = (v: any) =>
    v === true || v === 1 || v === "1" || v === "true";

  // Solo servicios activos para el selector del modal "Añadir servicio"
  const serviciosActivos = useMemo(
    () => (servicios ?? []).filter((s: any) => isActive((s as any)?.activo)),
    [servicios]
  )

  // Orden
  const { data: orden, isLoading, error } = useQuery({
    queryKey: ["orden", id],
    queryFn: () => OrdenServicioService.ordenServicioObtenerOrdenServicio(id),
  })

  // Asignaciones de la orden (leer SIEMPRE por orden_id)
  const { data: asignaciones = [], isFetching: fetchingAsignaciones } = useQuery({
    queryKey: ["asignaciones-orden", id],
    queryFn: async () => {
      const Svc: any = AsignacionesService as any
      const direct =
        Svc.asignacionesListarPorOrden ??
        Svc.asignacionesListarAsignacionesPorOrden ??
        Svc.listarPorOrden ??
        null
      if (direct) return (await direct(id)) ?? []
      const list: any[] =
        (await (Svc.asignacionesListarAsignaciones?.() ?? Svc.list?.())) ?? []
      return list.filter((a) => String(a.orden_id) === String(id))
    },
    staleTime: 30_000,
  })

  // --- Helper: fecha+hora -> timestamp
  function toTS(a: any): number {
    const f = String(a?.fecha ?? "")
    const h = String(a?.hora_inicio ?? "")
    const hhmm = h.length >= 5 ? h.slice(0, 5) : h
    const iso = `${f}T${hhmm || "00:00"}:00`
    const t = Date.parse(iso)
    return isNaN(t) ? 0 : t
  }

  // Ordenadas por cercanía a "ahora": primero futuras (más próximas -> más lejanas),
  // luego pasadas (más recientes -> más antiguas)
  const sortedAsignaciones = useMemo(() => {
    const now = Date.now()
    return [...(asignaciones ?? [])].sort((a, b) => {
      const ta = toTS(a)
      const tb = toTS(b)
      const aFuture = ta >= now
      const bFuture = tb >= now

      // Futuras primero
      if (aFuture !== bFuture) return aFuture ? -1 : 1

      // Dentro del mismo grupo: por proximidad a ahora
      const da = Math.abs(ta - now)
      const db = Math.abs(tb - now)
      if (da !== db) return da - db

      // Desempate estable por timestamp
      return ta - tb
    })
  }, [asignaciones])

  // Asignación visible: 1) alguna de HOY, 2) si no hay, la próxima FUTURA,
  // 3) si tampoco hay, la más cercana en el pasado (ya lo cubre el array ordenado)

  const asignacionActual = useMemo(() => {
    if (!sortedAsignaciones.length) return null

    // YYYY-MM-DD local (sin UTC)
    const d = new Date()
    const todayStr =
      `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
    const now = Date.now()

    // 1) Priorizar asignaciones del día de hoy (aunque ya hayan pasado)
    const delDia = sortedAsignaciones.filter(a => String(a.fecha) === todayStr)
    if (delDia.length) {
      return delDia.reduce((best, a) => {
        const delta = Math.abs(toTS(a) - now)
        const bestDelta = Math.abs(toTS(best) - now)
        return delta < bestDelta ? a : best
      }, delDia[0])
    }

    // 2) Si no hay de hoy, tomar la primera futura
    const futuras = sortedAsignaciones.filter(a => toTS(a) >= now)
    return futuras[0] ?? sortedAsignaciones[0] ?? null
  }, [sortedAsignaciones])

  // Poner la asignación visible en primer lugar de la tabla
  const asignacionesParaTabla = useMemo(() => {
    if (!sortedAsignaciones.length) return []
    if (!asignacionActual) return sortedAsignaciones
    const idActual = String(asignacionActual.id)
    const resto = sortedAsignaciones.filter(a => String(a.id) !== idActual)
    return [asignacionActual, ...resto]
  }, [sortedAsignaciones, asignacionActual])


  const servicioInfo = useMemo(() => {
    const m = new Map<string, { nombre: string; descripcion?: string }>()
      ; (servicios ?? []).forEach((s: any) =>
        m.set(String(s.id), { nombre: s.nombre, descripcion: (s as any)?.descripcion ?? "" })
      )
    return (sid?: string) =>
      sid ? m.get(String(sid)) ?? { nombre: String(sid).slice(0, 6), descripcion: "" } : undefined
  }, [servicios])

  const prefillAvailability = useMemo(() => {
    const detalles = ((orden as any)?.detalles ?? []) as Array<{ servicio_id: string }>
    const servicioId =
      (asignacionActual && asignacionActual.tipo_servicio_id && String(asignacionActual.tipo_servicio_id)) ||
      (detalles[0] && String(detalles[0].servicio_id)) ||
      ""
    const zonaId = (asignacionActual && asignacionActual.zona_id && String(asignacionActual.zona_id)) || ""
    const fecha = (asignacionActual && asignacionActual.fecha) || new Date().toISOString().slice(0, 10)
    return { zonaId, servicioId, fecha }
  }, [asignacionActual, orden])

  // ------- Alta rápida de línea -------
  const [nuevoServicioId, setNuevoServicioId] = useState<string>("")
  const [cantidad, setCantidad] = useState<number>(1)
  const [descripcion, setDescripcion] = useState<string>("")
  const [precioUnitario, setPrecioUnitario] = useState<number>(0)
  const totalLinea = calcTotal(cantidad, precioUnitario)

  // Modal Añadir servicio
  const [isAddOpen, setIsAddOpen] = useState(false)
  const openAdd = () => {
    setNuevoServicioId("")
    setCantidad(1)
    setDescripcion("")
    setPrecioUnitario(0)
    setIsAddOpen(true)
  }
  const closeAdd = () => setIsAddOpen(false)

  const addLinea = useMutation({
    mutationFn: async () =>
      DetalleOrdenServicioService.detalleOrdenServicioCrearDetalleOrdenServicio({
        orden_id: id as any,
        servicio_id: nuevoServicioId as any,
        cantidad,
        descripcion,
        precio_unitario: precioUnitario,
        total: totalLinea,
      }),
    onSuccess: () => {
      showSuccessToast("Servicio añadido")
      qc.invalidateQueries({ queryKey: ["orden", id] })
      closeAdd()
    },
    onError: () => showErrorToast("No se pudo añadir"),
  })

  const removeLinea = useMutation({
    mutationFn: (detalleId: UUID) =>
      DetalleOrdenServicioService.detalleOrdenServicioEliminarDetalleOrdenServicio(detalleId),
    onSuccess: () => {
      showSuccessToast("Servicio eliminado")
      qc.invalidateQueries({ queryKey: ["orden", id] })
    },
    onError: () => showErrorToast("No se pudo eliminar"),
  })

  // === modal para conflicto de validación ===
  const [forceDialogOpen, setForceDialogOpen] = useState(false)
  const [forceAsignacion, setForceAsignacion] = useState<any | null>(null)
  const [forceMode, setForceMode] = useState<"confirmar" | "finalizar">("confirmar")

  const conflictDescription = (a: any) => {
    const arr =
      (a?.motivos_conflicto as string[]) ||
      (a?.motivos as string[]) ||
      (a?.detalle_validacion as string[]) ||
      (a?.conflictos as string[]) ||
      null
    if (Array.isArray(arr) && arr.length) return arr.join(" · ")
    const str =
      (a?.motivo_conflicto as string) ||
      (a?.detalle_conflicto as string) ||
      (a?.validacion_mensaje as string) ||
      ""
    return str || "La validación devolvió 'conflicto' (capacidad, solapamientos o restricciones horarias)."
  }

  const confirmarPrimeraAsignacion = useMutation({
    mutationKey: ["confirmar-primera-asignacion", id],
    mutationFn: async (input: { a: any; force?: boolean }) => {
      const a = input.a
      const payload: any = {
        zona_id: a.zona_id,
        tipo_servicio_id: a.tipo_servicio_id,
        fecha: a.fecha,
        hora_inicio: a.hora_inicio,
        duracion_total: a.duracion_total ?? 60,
        orden_id: a.orden_id,
        estado_validacion: a.estado_validacion ?? "pendiente",
        estado_confirmacion: EstadoConfirmacion.CONFIRMADO,
        ...(a.recurso_id ? { recurso_id: a.recurso_id } : {}),
        ...(a.tecnico_id ? { tecnico_id: a.tecnico_id } : {}),
      } as any

      return AsignacionesService.asignacionesActualizarAsignacion(
        String(a.id),
        payload,
        input.force === true // <- clave: forzar va en QUERY
      )
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
      qc.invalidateQueries({ queryKey: ["orden", id] })
      showSuccessToast("Asignación confirmada")
    },
    onError: () => showErrorToast("No se pudo confirmar la asignación"),
  })

  // === Finalizar (resolver) con soporte de ?forzar= ===
  const resolverAsignacionActual = useMutation({
    mutationKey: ["resolver-asignacion-actual", id],
    mutationFn: async (input: { a: any; force?: boolean }) => {
      const a = input.a
      const payload: ServicioAsignadoUpdate = {
        zona_id: a.zona_id,
        tipo_servicio_id: a.tipo_servicio_id,
        fecha: a.fecha,
        hora_inicio: a.hora_inicio,
        duracion_total: a.duracion_total ?? 60,
        orden_id: a.orden_id,
        estado_validacion: a.estado_validacion ?? "pendiente",
        estado_confirmacion: "realizado",
        ...(a.recurso_id ? { recurso_id: a.recurso_id } : {}),
        ...(a.tecnico_id ? { tecnico_id: a.tecnico_id } : {}),
      } as any

      return AsignacionesService.asignacionesActualizarAsignacion(
        String(a.id),
        payload,
        input.force === true // <- clave: forzar va en QUERY
      )
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
      qc.invalidateQueries({ queryKey: ["orden", id] })
      showSuccessToast("Asignación resuelta")
    },
    onError: () => showErrorToast("No se pudo resolver la asignación"),
  })

  const cambiarEstado = useMutation({
    mutationFn: (arg: string | { nuevo_estado: string; forzar?: boolean }) => {
      const payload = typeof arg === "string" ? { nuevo_estado: arg } : arg
      return OrdenServicioService.ordenServicioCambiarEstadoOrden(id, payload as any)
    },
    onSuccess: () => {
      showSuccessToast("Estado actualizado")
      qc.invalidateQueries({ queryKey: ["orden", id] })
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
    },
    onError: () => showErrorToast("No se pudo cambiar el estado"),
  })

  const eliminarAsignacion = useMutation({
    mutationFn: (asignacionId: UUID) =>
      AsignacionesService.asignacionesEliminarAsignacion(asignacionId),
    onSuccess: () => {
      showSuccessToast("Asignación eliminada")
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
      qc.invalidateQueries({ queryKey: ["orden", id] })
    },
    onError: () => showErrorToast("No se pudo eliminar la asignación"),
  })

  // ------ Editar línea (detalle) ------
  const [editLinea, setEditLinea] = useState<any | null>(null)
  const openEdit = (d: any) => setEditLinea({ ...d })
  const closeEdit = () => setEditLinea(null)

  const updateLinea = useMutation({
    mutationFn: async (payload: any) =>
      DetalleOrdenServicioService
        .detalleOrdenServicioActualizarDetalleOrdenServicio(String(editLinea.id), payload),
    onSuccess: () => {
      showSuccessToast("Línea actualizada")
      qc.invalidateQueries({ queryKey: ["orden", id] })
      closeEdit()
    },
    onError: () => showErrorToast("No se pudo actualizar la línea"),
  })

  // ---- Renders condicionales ----
  if (isLoading) {
    return (
      <Box display="flex" justifyContent="center" py={10}>
        <Spinner size="lg" />
      </Box>
    )
  }
  if (error || !orden) {
    return (
      <Container maxW="full" py={10}>
        <Heading size="md">Orden no encontrada</Heading>
      </Container>
    )
  }

  const idShort = String(orden.id).slice(-6)

  return (
    <Container maxW="full" py={6}>
      {/* Cabecera */}
      <Box mb={4}>
        <Flex
          direction={{ base: "column", md: "row" }}
          justify="space-between"
          align={{ base: "stretch", md: "flex-start" }}
          gap={1}
        >
          <Box flex="1 1 auto">
            <Heading size="lg" mb={1}>Orden #{idShort}</Heading>
            <Text color="fg.muted">
              Cliente: {(orden as any)?.cliente?.nombre ?? "—"} · Dirección: {(orden as any)?.direccion?.etiqueta ?? "—"}
            </Text>
          </Box>

          {/* Estado + acciones */}
          <Box borderWidth="1px" borderRadius="lg" bg="white" p={3} flexShrink={0} alignSelf={{ base: "stretch", md: "flex-start" }}>
            <HStack gap={6} align="center">
              {/* === Estado de la orden con color === */}
              <Box
                px={2}
                py={1}
                bg={orderEstadoColors[orden.estado ?? ""] ?? "gray.100"}
                border="1px solid"
                borderColor="gray.300"
                borderRadius="md"
                boxShadow="xs"
                fontSize="xs"
                fontWeight="semibold"
                minW="140px"
                textAlign="center"
              >
                Estado: {capitalize(orden.estado ?? "")}
              </Box>

              <HStack gap={2}>
                <Button
                  size="sm"
                  onClick={() => {
                    const visible = asignacionActual
                    if (visible?.estado_validacion === "conflicto") {
                      setForceAsignacion(visible)
                      setForceMode("confirmar")
                      setForceDialogOpen(true)
                      return
                    }
                    cambiarEstado.mutate("confirmada", {
                      onSuccess: () => {
                        if (visible?.id) {
                          confirmarPrimeraAsignacion.mutate({ a: visible })
                        }
                      },
                    })
                  }}
                  disabled={cambiarEstado.isPending || confirmarPrimeraAsignacion.isPending}
                >
                  Confirmar
                </Button>
                <Button
                  size="sm"
                  onClick={() => {
                    const visible = asignacionActual
                    if (visible?.estado_validacion === "conflicto") {
                      setForceAsignacion(visible)
                      setForceMode("finalizar")
                      setForceDialogOpen(true)
                      return
                    }
                    cambiarEstado.mutate("finalizada", {
                      onSuccess: () => {
                        if (visible?.id) {
                          resolverAsignacionActual.mutate({ a: visible, force: false })
                        }
                      },
                    })
                  }}
                  disabled={cambiarEstado.isPending || resolverAsignacionActual.isPending}
                >
                  Finalizar
                </Button>
                <Button
                  size="sm"
                  colorPalette="red"
                  variant="subtle"
                  onClick={() =>
                    cambiarEstado.mutate(
                      { nuevo_estado: "cancelada" },
                      {
                        onSuccess: async () => {
                          try {
                            await Promise.allSettled(
                              (asignaciones ?? []).map((a: any) =>
                                AsignacionesService.asignacionesEliminarAsignacion(String(a.id))
                              )
                            )
                          } finally {
                            qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
                            qc.invalidateQueries({ queryKey: ["orden", id] })
                          }
                        },
                      }
                    )
                  }
                  disabled={cambiarEstado.isPending}
                >
                  Cancelar
                </Button>


              </HStack>
            </HStack>
          </Box>
        </Flex>
      </Box>

      <Tabs.Root defaultValue="asignacion" variant="subtle">
        <Tabs.List>
          <Tabs.Trigger value="asignacion">Asignación</Tabs.Trigger>
          <Tabs.Trigger value="servicios">Servicios de la orden</Tabs.Trigger>
        </Tabs.List>
        {/* --- TAB: ASIGNACIÓN --- */}
        <Tabs.Content value="asignacion">
          <Panel title="Asignación">
            {fetchingAsignaciones ? (
              <Spinner />
            ) : (asignaciones ?? []).length === 0 ? (
              <VStack align="start" gap={3}>
                <Text>No hay asignación.</Text>
                <Button
                  onClick={() =>
                    navigate({
                      to: "/$dominio/planning/new",
                      params: { dominio: dominioVal! },
                      search: { orderId: String(orden.id) },
                    })
                  }
                >
                  Solicitar asignación
                </Button>
              </VStack>
            ) : (
              <VStack align="start" gap={3}>
                {asignacionActual && (
                  <Flex
                    direction={{ base: "column", md: "row" }}
                    align={{ base: "flex-start", md: "center" }}
                    justify="space-between"
                    gap={3}
                    w="full"
                  >
                    <HStack gap={2} wrap="wrap">
                      <Tag.Root><Tag.Label>Fecha: {asignacionActual.fecha}</Tag.Label></Tag.Root>
                      <Tag.Root><Tag.Label>Hora: {String(asignacionActual.hora_inicio ?? "").slice(0, 5)}</Tag.Label></Tag.Root>
                      {"duracion_total" in asignacionActual && (
                        <Tag.Root><Tag.Label>Duración: {asignacionActual.duracion_total} min</Tag.Label></Tag.Root>
                      )}
                      {"estado_confirmacion" in asignacionActual && (
                        // === Estado de confirmación con color ===
                        <Box
                          px={2}
                          py={1}
                          bg={confirmacionColors[asignacionActual.estado_confirmacion ?? ""] ?? "gray.100"}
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
                          Estado: {capitalize(asignacionActual.estado_confirmacion ?? "")}
                        </Box>
                      )}
                      {"estado_validacion" in asignacionActual && (
                        <Tag.Root><Tag.Label>Validación: {asignacionActual.estado_validacion}</Tag.Label></Tag.Root>
                      )}
                    </HStack>

                    <HStack gap={2} wrap="wrap" justify="flex-end">
                      <Button
                        variant="subtle"
                        onClick={() =>
                          navigate({
                            to: "/$dominio/planning/new",
                            params: { dominio: dominioVal! },
                            search: { asignacionId: String(asignacionActual.id) },
                          })
                        }
                      >
                        Editar
                      </Button>
                      <Button
                        variant="subtle"
                        colorPalette="red"
                        onClick={() => eliminarAsignacion.mutate(String(asignacionActual.id))}
                      >
                        Eliminar
                      </Button>
                      <Button
                        onClick={() =>
                          navigate({
                            to: "/$dominio/planning/availability",
                            params: { dominio: dominioVal! },
                            search: {
                              zonaId: prefillAvailability.zonaId,
                              servicioId: prefillAvailability.servicioId,
                              fecha: prefillAvailability.fecha,
                              orderId: String(orden.id),
                              preferHora: "",
                              ignoreAsignacionId: ""
                            },
                          })
                        }
                      >
                        Crear otra asignación
                      </Button>
                    </HStack>
                  </Flex>
                )}

                {/* Historial */}
                <Box w="full" pt={2}>
                  <Table.Root>
                    <Table.Header>
                      <Table.Row>
                        <Table.ColumnHeader>Fecha</Table.ColumnHeader>
                        <Table.ColumnHeader>Hora</Table.ColumnHeader>
                        <Table.ColumnHeader>Zona</Table.ColumnHeader>
                        <Table.ColumnHeader>Estado</Table.ColumnHeader>
                        <Table.ColumnHeader>Acciones</Table.ColumnHeader>
                      </Table.Row>
                    </Table.Header>
                    <Table.Body>
                      {asignacionesParaTabla.map((a: any) => (
                        <Table.Row key={a.id}>
                          <Table.Cell>{a.fecha}</Table.Cell>
                          <Table.Cell>{String(a.hora_inicio ?? "").slice(0, 5)}</Table.Cell>
                          <Table.Cell>{zonaNombre(a.zona_id)}</Table.Cell>
                          <Table.Cell>
                            {/* === Estado (columna) con color como en dashboard) === */}
                            <Box
                              px={2}
                              py={1}
                              bg={confirmacionColors[a.estado_confirmacion ?? ""] ?? "gray.100"}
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
                              {capitalize(a.estado_confirmacion ?? "—")}
                            </Box>
                          </Table.Cell>
                          <Table.Cell>
                            <HStack gap={2}>
                              <Button
                                size="xs"
                                variant="subtle"
                                onClick={() =>
                                  navigate({
                                    to: "/$dominio/planning/new",
                                    params: { dominio: dominioVal! },
                                    search: { asignacionId: String(a.id) },
                                  })
                                }
                              >
                                Editar
                              </Button>
                              <Button
                                size="xs"
                                variant="subtle"
                                colorPalette="red"
                                onClick={() => eliminarAsignacion.mutate(String(a.id))}
                              >
                                Eliminar
                              </Button>
                            </HStack>
                          </Table.Cell>
                        </Table.Row>
                      ))}
                    </Table.Body>
                  </Table.Root>
                </Box>
              </VStack>
            )}
          </Panel>
        </Tabs.Content>

        {/* --- TAB: SERVICIOS --- */}
        <Tabs.Content value="servicios">
          <Panel
            title="Servicios de la orden"
            right={<Button size="sm" onClick={openAdd}>Añadir servicio</Button>}
          >
            <Table.Root>
              <Table.Header>
                <Table.Row>
                  <Table.ColumnHeader>Servicio</Table.ColumnHeader>
                  <Table.ColumnHeader>Detalles</Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right">Cantidad</Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right">Unitario</Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right">Total</Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right"></Table.ColumnHeader>
                </Table.Row>
              </Table.Header>
              <Table.Body>
                {(orden.detalles ?? []).map((d: any) => {
                  const info = servicioInfo(String(d.servicio_id))
                  return (
                    <Table.Row key={d.id}>
                      <Table.Cell>
                        <VStack align="start" gap={0}>
                          <Text fontWeight="semibold" fontSize="sm">
                            {info?.nombre}
                          </Text>
                          {info?.descripcion && (
                            <Text fontSize="xs" color="gray.600">
                              {info.descripcion}
                            </Text>
                          )}
                        </VStack>
                      </Table.Cell>
                      <Table.Cell>{d.descripcion ?? "—"}</Table.Cell>
                      <Table.Cell textAlign="right">{d.cantidad}</Table.Cell>
                      <Table.Cell textAlign="right">{money(d.precio_unitario)}</Table.Cell>
                      <Table.Cell textAlign="right">{money(d.total)}</Table.Cell>
                      <Table.Cell textAlign="right">
                        <HStack justify="end" gap={2}>
                          <Button size="xs" variant="subtle" onClick={() => openEdit(d)}>
                            Editar
                          </Button>
                          <Button
                            size="xs"
                            variant="subtle"
                            colorPalette="red"
                            onClick={() => removeLinea.mutate(String(d.id))}
                          >
                            Eliminar
                          </Button>
                        </HStack>
                      </Table.Cell>
                    </Table.Row>
                  )
                })}
              </Table.Body>
            </Table.Root>
          </Panel>
        </Tabs.Content>

      </Tabs.Root>

      {/* Modal Añadir servicio */}
      <Dialog.Root open={isAddOpen} onOpenChange={(details: any) => setIsAddOpen(!!details.open)}>
        <Dialog.Backdrop />
        <Dialog.Positioner>
          <Dialog.Content>
            <Dialog.Header>
              <Dialog.Title>Añadir servicio</Dialog.Title>
            </Dialog.Header>
            <Dialog.Body>
              <VStack align="stretch" gap={3}>
                <CSelect value={nuevoServicioId} onChange={(e) => setNuevoServicioId(e.target.value)}>
                  <option value="">— Seleccionar —</option>
                  {(serviciosActivos ?? []).map((s: any) => (
                    <option key={s.id} value={s.id}>{s.nombre}</option>
                  ))}
                  {serviciosActivos.length === 0 && (
                    <option value="" disabled>No hay servicios activos</option>
                  )}
                </CSelect>

                <Input
                  placeholder="Detalles (m², habitaciones, BTU, etc.)"
                  value={descripcion}
                  onChange={(e) => setDescripcion(e.target.value)}
                />

                <HStack>
                  <Input
                    type="number"
                    min={1}
                    step={1}
                    value={cantidad}
                    onChange={(e) => setCantidad(Number(e.target.value))}
                    maxW="140px"
                    aria-label="Cantidad"
                  />
                  <Input
                    type="number"
                    min={0}
                    step="0.01"
                    value={Number.isFinite(precioUnitario) ? precioUnitario : 0}
                    onChange={(e) => setPrecioUnitario(parseFloat(e.target.value))}
                    maxW="180px"
                    aria-label="Precio unitario"
                    placeholder="Precio unitario"
                  />
                  <Text flex="1" textAlign="right">
                    <b>Total:</b> {money(totalLinea)}
                  </Text>
                </HStack>
              </VStack>
            </Dialog.Body>
            <Dialog.Footer>
              <HStack justify="end" w="full" gap={2}>
                <Button variant="subtle" onClick={closeAdd}>Cancelar</Button>
                <Button onClick={() => addLinea.mutate()} disabled={!nuevoServicioId}>Añadir</Button>
              </HStack>
            </Dialog.Footer>
            <Dialog.CloseTrigger />
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>

      {/* Modal Editar servicio */}
      {editLinea && (
        <Dialog.Root open={!!editLinea} onOpenChange={(d: any) => !d.open && closeEdit()}>
          <Dialog.Backdrop />
          <Dialog.Positioner>
            <Dialog.Content>
              <Dialog.Header>
                <Dialog.Title>Editar servicio</Dialog.Title>
              </Dialog.Header>
              <Dialog.Body>
                <VStack align="stretch" gap={3}>
                  <Text fontSize="sm" color="gray.600">
                    {servicioInfo(String(editLinea.servicio_id))?.nombre}
                  </Text>

                  <Input
                    value={editLinea.descripcion ?? ""}
                    onChange={(e) =>
                      setEditLinea((p: any) => ({ ...p, descripcion: e.target.value }))
                    }
                    placeholder="Detalles (m², habitaciones, BTU, etc.)"
                  />

                  <HStack>
                    <Input
                      type="number"
                      min={1}
                      step={1}
                      value={editLinea.cantidad ?? 1}
                      onChange={(e) =>
                        setEditLinea((p: any) => ({ ...p, cantidad: Number(e.target.value) }))
                      }
                      maxW="140px"
                    />
                    <Input
                      type="number"
                      min={0}
                      step="0.01"
                      value={editLinea.precio_unitario ?? 0}
                      onChange={(e) =>
                        setEditLinea((p: any) => ({ ...p, precio_unitario: parseFloat(e.target.value) }))
                      }
                      maxW="180px"
                      placeholder="Precio unitario"
                    />
                    <Text flex="1" textAlign="right">
                      <b>Total:</b>{" "}
                      {money(
                        calcTotal(
                          Number(editLinea.cantidad ?? 1),
                          Number(editLinea.precio_unitario ?? 0)
                        )
                      )}
                    </Text>
                  </HStack>
                </VStack>
              </Dialog.Body>
              <Dialog.Footer>
                <HStack justify="end" w="full" gap={2}>
                  <Button variant="subtle" onClick={closeEdit}>Cancelar</Button>
                  <Button
                    onClick={() =>
                      updateLinea.mutate({
                        descripcion: editLinea.descripcion ?? "",
                        cantidad: Number(editLinea.cantidad ?? 1),
                        precio_unitario: Number(editLinea.precio_unitario ?? 0),
                        total: calcTotal(
                          Number(editLinea.cantidad ?? 1),
                          Number(editLinea.precio_unitario ?? 0)
                        ),
                      })
                    }
                  >
                    Guardar
                  </Button>
                </HStack>
              </Dialog.Footer>
              <Dialog.CloseTrigger />
            </Dialog.Content>
          </Dialog.Positioner>
        </Dialog.Root>
      )}

      {/* === Modal conflicto de validación (confirmar/finalizar) === */}
      {forceAsignacion && (
        <Dialog.Root open={forceDialogOpen} onOpenChange={(d: any) => setForceDialogOpen(!!d.open)}>
          <Dialog.Backdrop />
          <Dialog.Positioner>
            <Dialog.Content>
              <Dialog.Header>
                <Dialog.Title>
                  {forceMode === "confirmar" ? "Conflicto en la asignación" : "Finalizar con conflicto"}
                </Dialog.Title>
              </Dialog.Header>
              <Dialog.Body>
                <VStack align="stretch" gap={2}>
                  <Text>
                    La asignación seleccionada tiene <b>conflictos</b> y no está validada.
                  </Text>
                  <Box borderWidth="1px" borderRadius="md" p={3} bg="gray.50">
                    <Text fontSize="sm" whiteSpace="pre-wrap">
                      {conflictDescription(forceAsignacion)}
                    </Text>
                  </Box>
                  <Text fontSize="sm" color="fg.muted">
                    Puedes cancelar para corregir la asignación o continuar igualmente (se enviará con <code>?forzar=true</code>).
                  </Text>
                </VStack>
              </Dialog.Body>
              <Dialog.Footer>
                <HStack justify="end" w="full" gap={2}>
                  <Button variant="subtle" onClick={() => setForceDialogOpen(false)}>Cancelar</Button>
                  <Button
                    onClick={() => {
                      const a = forceAsignacion
                      setForceDialogOpen(false)
                      if (!a?.id) return
                      if (forceMode === "confirmar") {
                        cambiarEstado.mutate({ nuevo_estado: "confirmada", forzar: true }, {
                          onSuccess: () => confirmarPrimeraAsignacion.mutate({ a, force: true }),
                        })
                      } else {
                        cambiarEstado.mutate({ nuevo_estado: "finalizada", forzar: true }, {
                          onSuccess: () => resolverAsignacionActual.mutate({ a, force: true }),
                        })
                      }
                    }}
                    loading={cambiarEstado.isPending || confirmarPrimeraAsignacion.isPending || resolverAsignacionActual.isPending}
                  >
                    {forceMode === "confirmar" ? "Confirmar igualmente" : "Finalizar igualmente"}
                  </Button>
                </HStack>
              </Dialog.Footer>
              <Dialog.CloseTrigger />
            </Dialog.Content>
          </Dialog.Positioner>
        </Dialog.Root>
      )}
    </Container>
  )
}

export default OrderDetailPage
