// src/routes/$dominio/planning/dashboard.tsx
import { useMemo, useState } from "react"
import {
  Box,
  Button,
  Container,
  Flex,
  Grid,
  Heading,
  HStack,
  Spinner,
  Stat,
  Table,
  Text,
  chakra,
  Separator,
} from "@chakra-ui/react"
import { createRoute, useNavigate } from "@tanstack/react-router"
import { useQuery } from "@tanstack/react-query"
import { DominioLayoutRoute } from "../_layout"
import {
  AsignacionesService,
  ServiciosService,
  ZonasGeograficasService,
  type ServicioAsignadoRead,
} from "@/client"
import { useDominio } from "@/hooks/useDominio"

const Select = chakra("select")

export const DominioPlanningDashboardRoute = createRoute({
  path: "/planning/dashboard",
  getParentRoute: () => DominioLayoutRoute,
  component: PlanningDashboardPage,
})

const todayYYYYMMDD = () => new Date().toISOString().slice(0, 10)
const capitalize = (s?: string) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "")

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

type KPI = {
  total: number
  pendiente: number
  confirmado: number
  realizado: number
  valido: number
  advertencia: number
  conflicto: number
}

function PlanningDashboardPage() {
  const navigate = useNavigate()
  const dominio = useDominio()

  const [fecha, setFecha] = useState<string>(todayYYYYMMDD())
  const [zonaFilter, setZonaFilter] = useState<string>("__all__")
  const [tipoFilter, setTipoFilter] = useState<string>("__all__")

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

  // Asignaciones (empresa)
  const { data: asignaciones, isLoading } = useQuery({
    queryKey: ["asignaciones"],
    queryFn: () => AsignacionesService.asignacionesListarAsignaciones(),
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

  // Filtros UI → lista del día
  const asignacionesFiltradas = useMemo(() => {
    let list = (asignaciones ?? []) as ServicioAsignadoRead[]
    if (fecha) list = list.filter((a) => String(a.fecha) === fecha)
    if (zonaFilter !== "__all__") list = list.filter((a) => String(a.zona_id) === zonaFilter)
    if (tipoFilter !== "__all__") list = list.filter((a) => String(a.tipo_servicio_id) === tipoFilter)
    // ordenamos por hora
    return [...list].sort((a, b) => String(a.hora_inicio).localeCompare(String(b.hora_inicio)))
  }, [asignaciones, fecha, zonaFilter, tipoFilter])

  // KPIs
  const kpi: KPI = useMemo(() => {
    const k: KPI = { total: 0, pendiente: 0, confirmado: 0, realizado: 0, valido: 0, advertencia: 0, conflicto: 0 }
    asignacionesFiltradas.forEach((a) => {
      k.total += 1
      if (a.estado_confirmacion === "pendiente") k.pendiente += 1
      if (a.estado_confirmacion === "confirmado") k.confirmado += 1
      if (a.estado_confirmacion === "realizado") k.realizado += 1
      if (a.estado_validacion === "valido") k.valido += 1
      if (a.estado_validacion === "advertencia") k.advertencia += 1
      if (a.estado_validacion === "conflicto") k.conflicto += 1
    })
    return k
  }, [asignacionesFiltradas])

  const resumenPorZona = useMemo(() => {
    const map = new Map<string, any>()
    asignacionesFiltradas.forEach((a) => {
      const key = String(a.zona_id)
      if (!map.has(key)) {
        map.set(key, { zonaLabel: zonaName(key), total: 0, pendiente: 0, confirmado: 0, realizado: 0, valido: 0, advertencia: 0, conflicto: 0 })
      }
      const z = map.get(key)!
      z.total += 1
      if (a.estado_confirmacion === "pendiente") z.pendiente += 1
      if (a.estado_confirmacion === "confirmado") z.confirmado += 1
      if (a.estado_confirmacion === "realizado") z.realizado += 1
      if (a.estado_validacion === "valido") z.valido += 1
      if (a.estado_validacion === "advertencia") z.advertencia += 1
      if (a.estado_validacion === "conflicto") z.conflicto += 1
    })
{
      const arr = Array.from(map.values())
      arr.sort((a, b) => a.zonaLabel.localeCompare(b.zonaLabel))
      return arr
    }  
  }, [asignacionesFiltradas, zonaName])

  return (
    <Container maxW="full" py={6}>
      <Heading size="lg" mb={1}>Dashboard</Heading>
      <Text mb={4} color="fg.muted">Resumen para <b>{fecha}</b></Text>

      {/* Filtros + CTAs */}
      <Box mb={4} borderWidth="1px" borderRadius="lg" bg="white">
        <Flex p={3} gap={3} wrap="wrap" align="end" justify="space-between">
          <HStack gap={3} wrap="wrap">
            <Box>
              <Text fontSize="sm" mb={1}>Fecha</Text>
              <input
                type="date"
                value={fecha}
                onChange={(e) => setFecha(e.target.value)}
                style={{ padding: 8, borderRadius: 6, border: "1px solid var(--chakra-colors-border)" }}
              />
            </Box>

            <Box>
              <Text fontSize="sm" mb={1}>Zona</Text>
              <Select maxW="xs" value={zonaFilter} onChange={(e) => setZonaFilter(e.target.value)}>
                <option value="__all__">Todas las zonas</option>
                {zonas?.map((z: any) => (
                  <option key={z.id} value={z.id}>{z.nombre}</option>
                ))}
              </Select>
            </Box>

            <Box>
              <Text fontSize="sm" mb={1}>Tipo de servicio</Text>
              <Select maxW="xs" value={tipoFilter} onChange={(e) => setTipoFilter(e.target.value)}>
                <option value="__all__">Todos</option>
                {servicios?.map((s: any) => (
                  <option key={s.id} value={s.id}>{s.nombre}</option>
                ))}
              </Select>
            </Box>
          </HStack>

          <HStack gap={2}>
            <Button onClick={() => navigate({ to: "/$dominio/planning/orders/new", params: { dominio: dominio! } })}>
              Crear orden
            </Button>
            <Button variant="subtle" onClick={() => navigate({ to: "/$dominio/planning/orders", params: { dominio: dominio! } })}>
              Ver órdenes
            </Button>
            <Button
              variant="subtle"
              onClick={() => {
                setZonaFilter("__all__")
                setTipoFilter("__all__")
                setFecha(todayYYYYMMDD())
              }}
            >
              Limpiar filtros
            </Button>
          </HStack>
        </Flex>
      </Box>

      {isLoading ? (
        <Flex justify="center" py={10}><Spinner size="lg" /></Flex>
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
          >
            <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg" bg="white">
              <Stat.Label>Total</Stat.Label>
              <Stat.ValueText>{kpi.total}</Stat.ValueText>
              <Stat.HelpText>Asignaciones</Stat.HelpText>
            </Stat.Root>

            <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg" bg={confirmacionColors.pendiente}>
              <Stat.Label>Pendientes</Stat.Label>
              <Stat.ValueText>
                {kpi.pendiente} ({kpi.total ? Math.round((kpi.pendiente / kpi.total) * 100) : 0}%)
              </Stat.ValueText>
              <Stat.HelpText>Confirmación</Stat.HelpText>
            </Stat.Root>

            <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg" bg={confirmacionColors.confirmado}>
              <Stat.Label>Confirmadas</Stat.Label>
              <Stat.ValueText>
                {kpi.confirmado} ({kpi.total ? Math.round((kpi.confirmado / kpi.total) * 100) : 0}%)
              </Stat.ValueText>
              <Stat.HelpText>Confirmación</Stat.HelpText>
            </Stat.Root>

            <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg" bg={confirmacionColors.realizado}>
              <Stat.Label>Realizadas</Stat.Label>
              <Stat.ValueText>
                {kpi.realizado} ({kpi.total ? Math.round((kpi.realizado / kpi.total) * 100) : 0}%)
              </Stat.ValueText>
              <Stat.HelpText>Confirmación</Stat.HelpText>
            </Stat.Root>

            <Stat.Root border="2px solid" borderColor={validacionColors.valido} p={3} borderRadius="lg" bg="white" boxShadow="xs">
              <Stat.Label>Válidas</Stat.Label>
              <Stat.ValueText>
                {kpi.valido} ({kpi.total ? Math.round((kpi.valido / kpi.total) * 100) : 0}%)
              </Stat.ValueText>
              <Stat.HelpText>Validación</Stat.HelpText>
            </Stat.Root>

            <Stat.Root border="2px solid" borderColor={validacionColors.advertencia} p={3} borderRadius="lg" bg="white" boxShadow="xs">
              <Stat.Label>Advertencias</Stat.Label>
              <Stat.ValueText>{kpi.advertencia}</Stat.ValueText>
              <Stat.HelpText>Validación</Stat.HelpText>
            </Stat.Root>

            <Stat.Root border="2px solid" borderColor={validacionColors.conflicto} p={3} borderRadius="lg" bg="white" boxShadow="xs">
              <Stat.Label>Conflictos</Stat.Label>
              <Stat.ValueText>{kpi.conflicto}</Stat.ValueText>
              <Stat.HelpText>Validación</Stat.HelpText>
            </Stat.Root>
          </Grid>

          {/* Resumen por zona */}
          <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden" mb={6}>
            <Box px={4} py={3} borderBottomWidth="1px">
              <Heading size="md">Resumen por zona · {fecha}</Heading>
            </Box>
            <Box p={4}>
              <Table.Root>
                <Table.Header>
                  <Table.Row>
                    <Table.ColumnHeader>Zona</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Total</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Pend.</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Conf.</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Real.</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Válidas</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Advert.</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Conflicto</Table.ColumnHeader>
                  </Table.Row>
                </Table.Header>
                <Table.Body>
                  {resumenPorZona.map((z: any) => (
                    <Table.Row key={z.zonaLabel}>
                      <Table.Cell><Text fontWeight="semibold">{z.zonaLabel}</Text></Table.Cell>
                      <Table.Cell textAlign="right">{z.total}</Table.Cell>
                      <Table.Cell textAlign="right">{z.pendiente}</Table.Cell>
                      <Table.Cell textAlign="right">{z.confirmado}</Table.Cell>
                      <Table.Cell textAlign="right">{z.realizado}</Table.Cell>
                      <Table.Cell textAlign="right">{z.valido}</Table.Cell>
                      <Table.Cell textAlign="right">{z.advertencia}</Table.Cell>
                      <Table.Cell textAlign="right">{z.conflicto}</Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Root>

              {resumenPorZona.length === 0 && (
                <Box p={4}><Text color="gray.600">Sin asignaciones para los filtros.</Text></Box>
              )}
            </Box>
          </Box>

          {/* Asignaciones del día */}
          {/* Asignaciones del día */}
          <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden">
            <Box px={4} py={3} borderBottomWidth="1px">
              <Heading size="md">Asignaciones del día</Heading>
            </Box>
            <Box p={4}>
              <Table.Root>
                <Table.Header>
                  <Table.Row>
                    <Table.ColumnHeader>Servicio</Table.ColumnHeader>
                    <Table.ColumnHeader>Zona</Table.ColumnHeader>
                    <Table.ColumnHeader>Hora</Table.ColumnHeader>
                    <Table.ColumnHeader>Validación</Table.ColumnHeader>
                    <Table.ColumnHeader>Confirmación</Table.ColumnHeader>
                    <Table.ColumnHeader>Orden ID</Table.ColumnHeader> {/* nueva columna */}
                    <Table.ColumnHeader textAlign="right">Acciones</Table.ColumnHeader>
                  </Table.Row>
                </Table.Header>
                <Table.Body>
                  {(asignacionesFiltradas ?? []).map((a) => (
                    <Table.Row key={a.id}>
                      <Table.Cell>{servicioName(String(a.tipo_servicio_id))}</Table.Cell>
                      <Table.Cell>{zonaName(String(a.zona_id))}</Table.Cell>
                      <Table.Cell>{String(a.hora_inicio).slice(0, 5)}</Table.Cell>
                      <Table.Cell>
                        <Box
                          px={2}
                          py={1}
                          bg="white"
                          border="2px solid"
                          borderColor={validacionColors[a.estado_validacion ?? ""] ?? "gray.300"}
                          borderRadius="md"
                          boxShadow="xs"
                          fontSize="xs"
                          fontWeight="semibold"
                          display="inline-block"
                          minW="84px"
                          textAlign="center"
                        >
                          {capitalize(a.estado_validacion ?? "")}
                        </Box>
                      </Table.Cell>
                      <Table.Cell>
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
                          {capitalize(a.estado_confirmacion ?? "")}
                        </Box>
                      </Table.Cell>
                      <Table.Cell>
                        {!!(a as any).orden_id ? `#${String((a as any).orden_id).slice(-6)}` : "-"}
                      </Table.Cell>
                      <Table.Cell textAlign="right">
                        <HStack gap={2} justify="end">
                          <Button
                            size="xs"
                            variant="subtle"
                            onClick={() =>
                              navigate({
                                to: "/$dominio/planning/availability",
                                params: { dominio: dominio! },
                                search: {
                                  zonaId: String(a.zona_id),
                                  servicioId: String(a.tipo_servicio_id),
                                  fecha: String(a.fecha),
                                  orderId: String(a.orden_id),
                                  preferHora: String(a.hora_inicio),
                                  ignoreAsignacionId: String(a.id),
                                },
                              })
                            }
                          >
                            Disponibilidad
                          </Button>
                          {!!(a as any).orden_id && (
                            <Button
                              size="xs"
                              onClick={() =>
                                navigate({
                                  to: "/$dominio/planning/orders/$id",
                                  params: { dominio: dominio!, id: String((a as any).orden_id) },
                                })
                              }
                            >
                              Ver orden
                            </Button>
                          )}
                        </HStack>
                      </Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Root>

              {(asignacionesFiltradas ?? []).length === 0 && (
                <Box p={4}>
                  <Text color="gray.600">No hay asignaciones para el día seleccionado.</Text>
                </Box>
              )}
            </Box>
          </Box>


          <Separator my={6} visibility="hidden" />
        </>
      )}
    </Container>
  )
}

export default PlanningDashboardPage
