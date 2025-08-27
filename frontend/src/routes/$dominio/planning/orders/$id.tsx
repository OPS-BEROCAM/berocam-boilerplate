// =============================
// src/routes/$dominio/planning/orders/$id.tsx
// Detalle de una Orden: cabecera + servicios (CRUD) + asignación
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

  // Catálogo de servicios
  const { data: servicios } = useQuery({
    queryKey: ["servicios"],
    queryFn: () => ServiciosService.serviciosListarServicios(),
    staleTime: 5 * 60_000,
  })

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

  // Asignación “actual”: la más reciente por fecha + hora
  const asignacionActual = useMemo(() => {
    if (!asignaciones?.length) return null
    const toTS = (a: any) => {
      const f = String(a.fecha ?? "")
      const h = String(a.hora_inicio ?? "")
      const hhmm = h.length >= 5 ? h.slice(0, 5) : h
      const iso = `${f}T${hhmm || "00:00"}:00`
      const t = Date.parse(iso)
      return isNaN(t) ? 0 : t
    }
    return [...asignaciones].sort((a, b) => toTS(a) - toTS(b)).at(-1) ?? null
  }, [asignaciones])

  const servicioInfo = useMemo(() => {
    const m = new Map<string, { nombre: string; descripcion?: string }>()
      ; (servicios ?? []).forEach((s: any) =>
        m.set(String(s.id), { nombre: s.nombre, descripcion: (s as any)?.descripcion ?? "" })
      )
    return (sid?: string) =>
      sid ? m.get(String(sid)) ?? { nombre: String(sid).slice(0, 6), descripcion: "" } : undefined
  }, [servicios])

  // Prefill disponibilidad (MOVIDO ANTES DE CUALQUIER RETURN)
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

  // Modal Añadir servicio
  const [isAddOpen, setIsAddOpen] = useState(false)
  const openAdd = () => {
    setNuevoServicioId("")
    setCantidad(1)
    setDescripcion("")
    setIsAddOpen(true)
  }
  const closeAdd = () => setIsAddOpen(false)

  const addLinea = useMutation({
    mutationFn: async () =>
      DetalleOrdenServicioService.detalleOrdenServicioCrearDetalleOrdenServicio({
        orden_id: id as any,                 // importa para vincular a la orden
        servicio_id: nuevoServicioId as any,
        cantidad,
        descripcion,
        precio_unitario: 0,
        total: 0,
      }),
    onSuccess: () => {
      showSuccessToast("Servicio añadido")
      qc.invalidateQueries({ queryKey: ["orden", id] })
      setNuevoServicioId("")
      setCantidad(1)
      setDescripcion("")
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

  const cambiarEstado = useMutation({
    mutationFn: (nuevo_estado: string) =>
      OrdenServicioService.ordenServicioCambiarEstadoOrden(id, { nuevo_estado } as any),
    onSuccess: () => {
      showSuccessToast("Estado actualizado")
      qc.invalidateQueries({ queryKey: ["orden", id] })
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

  // ---- Renders condicionales (después de TODOS los hooks) ----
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
      {/* Cabecera: título/cliente a la izquierda + estado/botones a la derecha */}
      <Box mb={4}>
        <Flex
          direction={{ base: "column", md: "row" }}
          justify="space-between"
          align={{ base: "stretch", md: "flex-start" }}
          gap={1}
        >
          {/* Izquierda: título + cliente/dirección */}
          <Box flex="1 1 auto">
            <Heading size="lg" mb={1}>Orden #{idShort}</Heading>
            <Text color="fg.muted">
              Cliente: {(orden as any)?.cliente?.nombre ?? "—"} · Dirección: {(orden as any)?.direccion?.etiqueta ?? "—"}
            </Text>
          </Box>

          {/* Derecha: estado + acciones */}
          <Box
            borderWidth="1px"
            borderRadius="lg"
            bg="white"
            p={3}
            flexShrink={0}
            //minW={{ md: "520px" }}        // ancho razonable en desktop; ajusta si quieres
            alignSelf={{ base: "stretch", md: "flex-start" }}
          >
            <HStack gap={6}>
              <Tag.Root><Tag.Label>Estado: {orden.estado}</Tag.Label></Tag.Root>
              <HStack gap={2}>
                <Button size="sm" onClick={() => cambiarEstado.mutate("confirmada")}>Confirmar</Button>
                <Button size="sm" onClick={() => cambiarEstado.mutate("finalizada")}>Finalizar</Button>
                <Button size="sm" colorPalette="red" variant="subtle" onClick={() => cambiarEstado.mutate("cancelada")}>
                  Cancelar
                </Button>
              </HStack>
            </HStack>
          </Box>
        </Flex>
      </Box>


      <Tabs.Root defaultValue="servicios" variant="subtle">
        <Tabs.List>
          <Tabs.Trigger value="servicios">Servicios de la orden</Tabs.Trigger>
          <Tabs.Trigger value="asignacion">Asignación</Tabs.Trigger>
        </Tabs.List>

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
                  <Table.ColumnHeader>Descripción</Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right">Cantidad</Table.ColumnHeader>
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

                          {/* Descripción en pequeño, color atenuado */}
                          {info?.descripcion && (
                            <Text fontSize="xs" color="gray.600">
                              {info.descripcion}
                            </Text>
                          )}
                        </VStack>
                      </Table.Cell>
                      <Table.Cell>{d.descripcion ?? "—"}</Table.Cell>
                      <Table.Cell textAlign="right">{d.cantidad}</Table.Cell>
                      <Table.Cell textAlign="right">
                        <Button
                          size="xs"
                          variant="subtle"
                          colorPalette="red"
                          onClick={() => removeLinea.mutate(String(d.id))}
                        >
                          Eliminar
                        </Button>
                      </Table.Cell>
                    </Table.Row>
                  )
                })}
              </Table.Body>
            </Table.Root>
          </Panel>
        </Tabs.Content>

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
                    {/* Izquierda: chips informativos */}
                    <HStack gap={2} wrap="wrap">

                      <Tag.Root><Tag.Label>Fecha: {asignacionActual.fecha}</Tag.Label></Tag.Root>
                      <Tag.Root><Tag.Label>Hora: {String(asignacionActual.hora_inicio ?? "").slice(0, 5)}</Tag.Label></Tag.Root>
                      {"duracion_total" in asignacionActual && (
                        <Tag.Root><Tag.Label>Duración: {asignacionActual.duracion_total} min</Tag.Label></Tag.Root>
                      )}

                      {"estado_validacion" in asignacionActual && (
                        <Tag.Root><Tag.Label>Validación: {asignacionActual.estado_validacion}</Tag.Label></Tag.Root>
                      )}
                      {"estado_confirmacion" in asignacionActual && (
                        <Tag.Root><Tag.Label>Confirmación: {asignacionActual.estado_confirmacion}</Tag.Label></Tag.Root>
                      )}
                    </HStack>

                    {/* Derecha: acciones */}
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
                        Buscar otra hora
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
                        <Table.ColumnHeader>Validación</Table.ColumnHeader>
                        <Table.ColumnHeader>Confirmación</Table.ColumnHeader>
                        <Table.ColumnHeader textAlign="right">Acciones</Table.ColumnHeader>
                      </Table.Row>
                    </Table.Header>
                    <Table.Body>
                      {asignaciones.map((a: any) => (
                        <Table.Row key={a.id}>
                          <Table.Cell>{a.fecha}</Table.Cell>
                          <Table.Cell>{String(a.hora_inicio ?? "").slice(0, 5)}</Table.Cell>
                          <Table.Cell>{String(a.zona_id ?? "").slice(0, 6)}</Table.Cell>
                          <Table.Cell>{a.estado_validacion ?? "—"}</Table.Cell>
                          <Table.Cell>{a.estado_confirmacion ?? "—"}</Table.Cell>
                          <Table.Cell textAlign="right">
                            <HStack justify="end" gap={2}>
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
                  {(servicios ?? []).map((s: any) => (
                    <option key={s.id} value={s.id}>{s.nombre}</option>
                  ))}
                </CSelect>
                <HStack>
                  <Input
                    type="number"
                    min={1}
                    step={1}
                    value={cantidad}
                    onChange={(e) => setCantidad(Number(e.target.value))}
                    maxW="140px"
                  />
                  <Input
                    placeholder="Descripción (opcional)"
                    value={descripcion}
                    onChange={(e) => setDescripcion(e.target.value)}
                  />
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
    </Container>
  )
}

export default OrderDetailPage
