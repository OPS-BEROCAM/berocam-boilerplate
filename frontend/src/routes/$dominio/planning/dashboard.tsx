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
  OpenAPI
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

  // Festivos de la zona seleccionada (incluye zona_id = null desde el backend)
  const { data: festivosZona } = useQuery({
    queryKey: ["festivos-zona", zonaFilter],
    queryFn: async () => {
      if (zonaFilter === "__all__") return []
      const base = (OpenAPI as any)?.BASE || ""
      const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"
      const url = `${String(base).replace(/\/$/, "")}/festivos/?zona_id=${zonaFilter}`
      const resp = await fetch(url, { credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      return (await resp.json()) as Festivo[]
    },
    enabled: zonaFilter !== "__all__",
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
  const zonaActual = useMemo(
    () => (zonas ?? []).find((z: any) => String(z.id) === zonaFilter),
    [zonas, zonaFilter]
  )

  const esDiaFestivoSeleccionado = useMemo(() => {
    if (!fecha || !festivosZona) return false
    const d = new Date(`${fecha}T00:00:00`)
    const day = d.getDate()
    const month = d.getMonth() + 1

    return festivosZona.some((f) => {
      if (f.recurrente) {
        return Number(f.dia) === day && Number(f.mes) === month
      }
      return f.fecha === fecha
    })
  }, [fecha, festivosZona])

  const isZonaCerrada = useMemo(() => {
    if (!zonaActual || zonaFilter === "__all__" || !fecha) return false
    const d = new Date(`${fecha}T00:00:00`)
    const dow = d.getDay() // 0=domingo ... 6=sábado
    const sabadoHabil = (zonaActual as any)?.sabado_habil ?? false
    const domingoHabil = (zonaActual as any)?.domingo_habil ?? false
    const festivoHabil = (zonaActual as any)?.festivo_habil ?? false

    if (dow === 6 && !sabadoHabil) return true
    if (dow === 0 && !domingoHabil) return true
    // Festivo del día y la zona NO trabaja en festivo → cerrado
    if (esDiaFestivoSeleccionado && !festivoHabil) return true

    return false
  }, [zonaActual, zonaFilter, fecha])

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
        map.set(key, { zonaLabel: zonaName(key), total: 0, pendiente: 0, confirmado: 0, realizado: 0, valido: 0, advertencia: 0, conflicto: 0 })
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
    {
      const arr = Array.from(map.values())
      arr.sort((a, b) => a.zonaLabel.localeCompare(b.zonaLabel))
      return arr
    }
  }, [asignacionesFiltradas, zonaName])

  return (
    <Container maxW="full"  pb ={6}> 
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
            <Button onClick={() => navigate({ to: "/$dominio/planning/orders/new",
               params: { dominio: dominio! }, 
               search: {zonaId: "", servicioId: "", opcionId: "", fecha: "", hora: "" } })}>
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
              <Stat.HelpText>Estado</Stat.HelpText>
            </Stat.Root>

            <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg" bg={confirmacionColors.confirmado}>
              <Stat.Label>Confirmadas</Stat.Label>
              <Stat.ValueText>
                {kpi.confirmado} ({kpi.total ? Math.round((kpi.confirmado / kpi.total) * 100) : 0}%)
              </Stat.ValueText>
              <Stat.HelpText>Estado</Stat.HelpText>
            </Stat.Root>

            <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg" bg={confirmacionColors.realizado}>
              <Stat.Label>Realizadas</Stat.Label>
              <Stat.ValueText>
                {kpi.realizado} ({kpi.total ? Math.round((kpi.realizado / kpi.total) * 100) : 0}%)
              </Stat.ValueText>
              <Stat.HelpText>Estado</Stat.HelpText>
            </Stat.Root>
          </Grid>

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
                    {/* (No mostrar columna de Validación) */}
                    <Table.ColumnHeader>Estado</Table.ColumnHeader>
                    <Table.ColumnHeader>Orden ID</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="center">Acciones</Table.ColumnHeader>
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
                      <Table.Cell>
                        <HStack gap={2} justify="center">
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

              {(asignacionesFiltradas ?? []).length === 0 && zonaFilter !== "__all__" && isZonaCerrada && (
                <Box p={4} border="1px solid var(--chakra-colors-yellow-200)" bg="yellow.50" borderRadius="lg" mt={3}>
                  <Text fontWeight="semibold">
                    La zona <b>{zonaName(zonaFilter)}</b> está cerrada el {fecha}.
                  </Text>
                  <Text fontSize="sm" color="gray.700">
                    Cambia la fecha o selecciona otra zona para ver asignaciones.
                  </Text>
                </Box>
              )}

              {(asignacionesFiltradas ?? []).length === 0 && !(zonaFilter !== "__all__" && isZonaCerrada) && (
                <Box p={4}>
                  <Text color="gray.600">No hay asignaciones para los filtros seleccionados.</Text>
                </Box>
              )}
            </Box>
          </Box>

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
                    <Table.ColumnHeader textAlign="right">Pendientes</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Confirmadas</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Realizadas</Table.ColumnHeader>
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
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Root>

              {resumenPorZona.length === 0 && (
                <Box p={4}><Text color="gray.600">Sin asignaciones para los filtros.</Text></Box>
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
