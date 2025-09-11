// =============================
// src/routes/$dominio/planning/orders/index.tsx
// Lista de Órdenes + filtros básicos y acciones
// =============================
import { createRoute, useNavigate } from "@tanstack/react-router"
import { DominioLayoutRoute } from "../../_layout"
import { useMemo, useState } from "react"
import { useQuery, useQueryClient, useMutation } from "@tanstack/react-query"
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
  chakra,
  Input,
  NativeSelect,
} from "@chakra-ui/react"
import {
  OrdenServicioService,
  ServiciosService,
} from "@/client"
import { useDominio } from "@/hooks/useDominio"
import useCustomToast from "@/hooks/useCustomToast"

const Select = chakra("select")
type UUID = string

export const DominioPlanningOrdersListRoute = createRoute({
  path: "/planning/orders",
  getParentRoute: () => DominioLayoutRoute,
  component: OrdersListPage,
})

function OrdersListPage() {
  const dominio = useDominio()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const { data: servicios } = useQuery({
    queryKey: ["servicios"],
    queryFn: () => ServiciosService.serviciosListarServicios(),
    staleTime: 5 * 60_000,
  })

  const { data: ordenes, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ["ordenes"],
    queryFn: () => OrdenServicioService.ordenServicioListarOrdenesServicio(),
    staleTime: 60_000,
  })

  // Filtros cliente-side
  const [q, setQ] = useState("")
  const [estado, setEstado] = useState<string>("__all__")
  const [zonaId, setZonaId] = useState<string>("__all__")

  const servicioName = useMemo(() => {
    const m = new Map<string, string>()
      ; (servicios ?? []).forEach((s: any) => m.set(String(s.id), s.nombre))
    return (id?: string) => (id ? m.get(String(id)) ?? String(id).slice(0, 6) : "")
  }, [servicios])

  const ordenesFiltradas = useMemo(() => {
    let list = (ordenes ?? []) as any[]
    if (q.trim()) {
      const s = q.toLowerCase().trim()
      list = list.filter((o) =>
        (o?.cliente?.nombre ?? "").toLowerCase().includes(s) ||
        (o?.direccion?.etiqueta ?? "").toLowerCase().includes(s) ||
        String(o.id).includes(s)
      )
    }
    if (estado !== "__all__") list = list.filter((o) => o.estado === estado)
    if (zonaId !== "__all__")
      list = list.filter((o) => String(o?.asignacion?.zona_id ?? "") === zonaId)
    // Orden: fecha_creacion DESC
    const toTs = (o: any) => {
      const raw = o?.fecha_creacion
      if (!raw) return 0
      const s = String(raw)
      // Normaliza microsegundos si vienen en ISO largo (YYYY-MM-DDTHH:mm:ss.SSSsss)
      const norm = s.length > 24 ? s.slice(0, 23) : s
      const t = Date.parse(norm)
      return Number.isNaN(t) ? 0 : t
    }
    list.sort((a, b) => toTs(b) - toTs(a))
    return list
  }, [ordenes, q, estado, zonaId])

  const cambiarEstado = useMutation({
    mutationFn: async (payload: { id: UUID; nuevo_estado: string }) => {
      return OrdenServicioService.ordenServicioCambiarEstadoOrden(
        payload.id,
        { nuevo_estado: payload.nuevo_estado } as any
      )
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["ordenes"] })
      showSuccessToast("Estado actualizado")
    },
    onError: () => showErrorToast("No se pudo cambiar el estado"),
  })

  return (
    <Container maxW="full" py={6}>
      <Heading size="lg" mb={2}>Órdenes</Heading>
      <Text mb={4}>Busca, filtra y gestiona órdenes. Desde aquí puedes ir al detalle y solicitar asignación.</Text>

      {/* Filtros */}
      <Box mb={4} borderWidth="1px" borderRadius="lg" p={3} bg="white">
        <HStack gap={3} wrap="wrap" align="end">
          <Box>
            <Text fontSize="sm" mb={1}>Buscar</Text>
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="#orden, cliente, etiqueta…" />
          </Box>
          <Box>
            <Text fontSize="sm" mb={1}>Estado</Text>
            <Select value={estado} onChange={(e) => setEstado(e.target.value)} maxW="xs">
              <option value="__all__">Todos</option>
              <option value="pendiente">pendiente</option>
              <option value="confirmada">confirmada</option>
              <option value="reagendada">reagendada</option>
              <option value="cancelada">cancelada</option>
              <option value="finalizada">finalizada</option>
            </Select>
          </Box>
          <Button onClick={() => { setQ(""); setEstado("__all__"); setZonaId("__all__") }} variant="subtle">Limpiar</Button>
          <Button
            onClick={() =>
              navigate({
                to: "/$dominio/planning/orders/new",
                params: { dominio: dominio! },
                // search requerido por validateSearch del wizard
                search: { zonaId: "", servicioId: "", fecha: "", hora: "" },
              })
            }
          >
            Crear orden
          </Button>
          <Button onClick={() => refetch()} loading={isFetching}>Refrescar</Button>
        </HStack>
      </Box>

      {isLoading ? (
        <Flex justify="center" py={10}><Spinner size="lg" /></Flex>
      ) : error ? (
        <Box borderWidth="1px" p={4} borderRadius="lg" bg="red.50">
          Error cargando órdenes.
        </Box>
      ) : (
        <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden">
          <Table.Root>
            <Table.Header>
              <Table.Row>
                <Table.ColumnHeader>#Orden</Table.ColumnHeader>
                <Table.ColumnHeader>Cliente</Table.ColumnHeader>
                <Table.ColumnHeader>Dirección</Table.ColumnHeader>
                <Table.ColumnHeader>Fecha/Hora creación</Table.ColumnHeader>
                <Table.ColumnHeader>Servicios</Table.ColumnHeader>
                <Table.ColumnHeader>Estado</Table.ColumnHeader>
                <Table.ColumnHeader textAlign="left">Acciones</Table.ColumnHeader>
              </Table.Row>
            </Table.Header>
            <Table.Body>
              {ordenesFiltradas.map((o: any) => {
                const idShort = String(o.id).slice(-6)
                const asg = o.asignacion
                const fecha = asg?.fecha ?? o.fecha_creacion?.slice(0, 10)
                const hora = asg?.fecha ?? o.fecha_creacion?.slice(11, 23)
                const serviciosIds = (o.detalles ?? []).map((d: any) => String(d.servicio_id))
                return (
                  <Table.Row key={o.id} _hover={{ bg: "gray.50" }}>
                    <Table.Cell><Text fontWeight="semibold">#{idShort}</Text></Table.Cell>
                    <Table.Cell>{o?.cliente?.nombre ?? "—"}</Table.Cell>
                    <Table.Cell>{o?.direccion?.etiqueta ?? "—"}</Table.Cell>
                    <Table.Cell>{fecha}{hora ? ` · ${hora}` : ""}</Table.Cell>
                    <Table.Cell>
                      <HStack gap={2} wrap="wrap">
                        {serviciosIds.map((sid: string) => (
                          <Tag.Root key={sid} size="sm" variant="subtle">
                            <Tag.Label>{servicioName(sid)}</Tag.Label>
                          </Tag.Root>
                        ))}
                      </HStack>
                    </Table.Cell>
                    <Table.Cell>{o.estado}</Table.Cell>
                    <Table.Cell textAlign="left">
                      <HStack justify="end" gap={2}>
                        <Button
                          size="sm"
                          variant="subtle"
                          onClick={() => navigate({
                            to: "/$dominio/planning/orders/$id",
                            params: { dominio: dominio!, id: String(o.id) }
                          })}
                        >
                          Ver
                        </Button>

                        {/* Selector de acción — si eligen reagendar, vamos a la pantalla de asignación */}
                        <NativeSelect.Root size="sm" maxW="44">
                          <NativeSelect.Field
                            value="__estado__"
                            onChange={(e: React.ChangeEvent<HTMLSelectElement>) => {
                              const val = e.currentTarget.value as
                                | "confirmada" | "reagendada" | "cancelada" | "finalizada" | "__estado__"
                              if (val === "__estado__") return
                              if (val === "reagendada") {
                                navigate({
                                  to: "/$dominio/planning/new",
                                  params: { dominio: dominio! },
                                  search: { orderId: String(o.id) }
                                })
                                return
                              }
                              cambiarEstado.mutate({ id: String(o.id), nuevo_estado: val as any })
                            }}
                          >
                            <option value="__estado__">Cambiar estado…</option>
                            <option value="confirmada">confirmada</option>
                            <option value="reagendada">reagendada</option>
                            <option value="cancelada">cancelada</option>
                            <option value="finalizada">finalizada</option>
                          </NativeSelect.Field>
                          <NativeSelect.Indicator />
                        </NativeSelect.Root>

                        <Button
                          size="sm"
                          onClick={() => navigate({
                            to: "/$dominio/planning/new",
                            params: { dominio: dominio! },
                            search: { orderId: String(o.id) }
                          })}
                        >
                          Asignar
                        </Button>
                      </HStack>
                    </Table.Cell>
                  </Table.Row>
                )
              })}
            </Table.Body>
          </Table.Root>
          {(ordenesFiltradas ?? []).length === 0 && (
            <Box p={4}><Text color="gray.600">No hay órdenes.</Text></Box>
          )}
        </Box>
      )}
    </Container>
  )
}

export default OrdersListPage
