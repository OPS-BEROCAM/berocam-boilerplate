// src/routes/$dominio/planning/dashboard.tsx
import { useMemo, useState } from "react"
import { FiPlus, FiList, FiTrash2, FiEye } from "react-icons/fi"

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
  Alert,
} from "@chakra-ui/react"
import { createRoute, useNavigate, redirect } from "@tanstack/react-router"
import { keepPreviousData, useQuery } from "@tanstack/react-query"
import { DominioLayoutRoute } from "../_layout"
import {
  ServiciosService,
  ZonasGeograficasService,
  type ServicioAsignadoRead,
  OpenAPI,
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

const Select = chakra("select")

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
  const { t } = useTranslation("$dominio")

  const [fecha, setFecha] = useState<string>(todayYYYYMMDD())
  const [zonaFilter, setZonaFilter] = useState<string>("__all__")
  const [tipoFilter, setTipoFilter] = useState<string>("__all__")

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

  // ✅ Asignaciones SOLO del día/filtros (server-side)
  const {
    data: asignaciones = [],
    isLoading,
    error,
    isPlaceholderData,
  } = useQuery<ServicioAsignadoRead[], Error>({
    queryKey: ["asignaciones-dashboard", fecha, zonaFilter, tipoFilter],
    enabled: !!fecha,
    queryFn: async () => {
      const params = new URLSearchParams()
      params.set("fecha", fecha)

      if (zonaFilter !== "__all__") params.set("zona_id", zonaFilter)
      if (tipoFilter !== "__all__") params.set("tipo_servicio_id", tipoFilter)

      const url = `${String(base).replace(/\/$/, "")}/asignaciones/?${params.toString()}`
      const resp = await fetch(url, { credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      return (await resp.json()) as ServicioAsignadoRead[]
    },
    staleTime: 30_000,
    placeholderData: keepPreviousData,
  })

  // Festivos de la zona seleccionada (incluye zona_id = null desde el backend)
  const { data: festivosZona } = useQuery({
    queryKey: ["festivos-zona", zonaFilter],
    queryFn: async () => {
      if (zonaFilter === "__all__") return []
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
    ;(zonas ?? []).forEach((z: any) => m.set(String(z.id), z.nombre))
    return (id?: string) => (id ? m.get(String(id)) ?? String(id).slice(0, 8) : "")
  }, [zonas])

  const servicioName = useMemo(() => {
    const m = new Map<string, string>()
    ;(servicios ?? []).forEach((s: any) => m.set(String(s.id), s.nombre))
    return (id?: string) => (id ? m.get(String(id)) ?? String(id).slice(0, 8) : "")
  }, [servicios])

  // Zona seleccionada (objeto)
  const zonaActual = useMemo(
    () => (zonas ?? []).find((z: any) => String(z.id) === zonaFilter),
    [zonas, zonaFilter],
  )

  const esDiaFestivoSeleccionado = useMemo(() => {
    if (!fecha || !festivosZona) return false
    const d = new Date(`${fecha}T00:00:00`)
    const day = d.getDate()
    const month = d.getMonth() + 1

    return festivosZona.some((f) => {
      if (f.recurrente) return Number(f.dia) === day && Number(f.mes) === month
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
    if (esDiaFestivoSeleccionado && !festivoHabil) return true

    return false
  }, [zonaActual, zonaFilter, fecha, esDiaFestivoSeleccionado])

  // Ya viene filtrado del servidor; aquí solo ordenamos por hora.
  const asignacionesFiltradas = useMemo(() => {
    const list = (asignaciones ?? []) as ServicioAsignadoRead[]
    return [...list].sort((a, b) =>
      String(a.hora_inicio).localeCompare(String(b.hora_inicio)),
    )
  }, [asignaciones])

  // KPIs
  const kpi: KPI = useMemo(() => {
    const k: KPI = {
      total: 0,
      pendiente: 0,
      confirmado: 0,
      realizado: 0,
      valido: 0,
      advertencia: 0,
      conflicto: 0,
    }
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
        map.set(key, {
          zonaLabel: zonaName(key),
          total: 0,
          pendiente: 0,
          confirmado: 0,
          realizado: 0,
          valido: 0,
          advertencia: 0,
          conflicto: 0,
        })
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
    const arr = Array.from(map.values())
    arr.sort((a, b) => a.zonaLabel.localeCompare(b.zonaLabel))
    return arr
  }, [asignacionesFiltradas, zonaName])

  return (
    <Container maxW="full" pb={6}>
      <Heading size="lg" mb={1}>
        {t("planningDashboard.title")}
      </Heading>
      <Text mb={4} color="fg.muted">
        {t("planningDashboard.summaryFor", { date: fecha })}
      </Text>

      {/* Filtros + CTAs */}
      <Box mb={4} borderWidth="1px" borderRadius="lg" bg="white">
        <Box p={3}>
          {/* FILA 1: filtros (izq) + limpiar (dcha) */}
          <Grid
            templateColumns={{ base: "1fr", md: "1fr auto" }}
            gap={3}
            alignItems="end"
          >
            <HStack gap={3} wrap="wrap">
              <Box>
                <Text fontSize="sm" mb={1}>
                  {t("planningDashboard.filters.date")}
                </Text>
                <input
                  type="date"
                  value={fecha}
                  onChange={(e) => setFecha(e.target.value)}
                  style={{
                    padding: 8,
                    borderRadius: 6,
                    border: "1px solid var(--chakra-colors-border)",
                  }}
                />
              </Box>

              <Box>
                <Text fontSize="sm" mb={1}>
                  {t("planningDashboard.filters.zone")}
                </Text>
                <Select
                  maxW="xs"
                  value={zonaFilter}
                  onChange={(e) => setZonaFilter(e.target.value)}
                >
                  <option value="__all__">
                    {t("planningDashboard.filters.allZones")}
                  </option>
                  {zonas?.map((z: any) => (
                    <option key={z.id} value={z.id}>
                      {z.nombre}
                    </option>
                  ))}
                </Select>
              </Box>

              <Box>
                <Text fontSize="sm" mb={1}>
                  {t("planningDashboard.filters.serviceType")}
                </Text>
                <Select
                  maxW="xs"
                  value={tipoFilter}
                  onChange={(e) => setTipoFilter(e.target.value)}
                >
                  <option value="__all__">
                    {t("planningDashboard.filters.allServices")}
                  </option>
                  {servicios?.map((s: any) => (
                    <option key={s.id} value={s.id}>
                      {s.nombre}
                    </option>
                  ))}
                </Select>
              </Box>
            </HStack>

            <Button
              variant="subtle"
              onClick={() => {
                setZonaFilter("__all__")
                setTipoFilter("__all__")
                setFecha(todayYYYYMMDD())
              }}
              gap={1}
              justifySelf={{ base: "start", md: "end" }}
            >
              <FiTrash2 />
              {t("planningDashboard.buttons.clearFilters")}
            </Button>
          </Grid>

          {/* FILA 2: CTAs abajo */}
          <HStack gap={2} wrap="wrap" mt={3}>
            <Button
              onClick={() =>
                navigate({
                  to: "/$dominio/planning/orders/new",
                  params: { dominio: dominio! },
                  search: {
                    zonaId: "",
                    servicioId: "",
                    opcionId: "",
                    fecha: "",
                    hora: "",
                  },
                })
              }
              gap={1}
            >
              <FiPlus />
              {t("planningDashboard.buttons.createOrder")}
            </Button>

            <Button
              variant="subtle"
              onClick={() =>
                navigate({
                  to: "/$dominio/planning/orders",
                  params: { dominio: dominio! },
                  search: { page: 1 },
                })
              }
              gap={1}
            >
              <FiList />
              {t("planningDashboard.buttons.viewOrders")}
            </Button>
          </HStack>
        </Box>
      </Box>

      {error ? (
        <Alert.Root status="error" mb={4}>
          <Alert.Indicator />
          <Alert.Description>
            {t("planningDashboard.error.loading")}
          </Alert.Description>
        </Alert.Root>
      ) : null}

      {isLoading ? (
        <Flex justify="center" py={10}>
          <Spinner size="lg" />
        </Flex>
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
            opacity={isPlaceholderData ? 0.6 : 1}
          >
            <Stat.Root
              border="1px solid var(--chakra-colors-border)"
              p={3}
              borderRadius="lg"
              bg="white"
            >
              <Stat.Label>{t("planningDashboard.kpi.total")}</Stat.Label>
              <Stat.ValueText>{kpi.total}</Stat.ValueText>
              <Stat.HelpText>{t("planningDashboard.kpi.assignments")}</Stat.HelpText>
            </Stat.Root>

            <Stat.Root
              border="1px solid var(--chakra-colors-border)"
              p={3}
              borderRadius="lg"
              bg={confirmacionColors.pendiente}
            >
              <Stat.Label>{t("planningDashboard.kpi.pending")}</Stat.Label>
              <Stat.ValueText>
                {kpi.pendiente} (
                {kpi.total ? Math.round((kpi.pendiente / kpi.total) * 100) : 0}
                %)
              </Stat.ValueText>
              <Stat.HelpText>{t("planningDashboard.kpi.status")}</Stat.HelpText>
            </Stat.Root>

            <Stat.Root
              border="1px solid var(--chakra-colors-border)"
              p={3}
              borderRadius="lg"
              bg={confirmacionColors.confirmado}
            >
              <Stat.Label>{t("planningDashboard.kpi.confirmed")}</Stat.Label>
              <Stat.ValueText>
                {kpi.confirmado} (
                {kpi.total ? Math.round((kpi.confirmado / kpi.total) * 100) : 0}
                %)
              </Stat.ValueText>
              <Stat.HelpText>{t("planningDashboard.kpi.status")}</Stat.HelpText>
            </Stat.Root>

            <Stat.Root
              border="1px solid var(--chakra-colors-border)"
              p={3}
              borderRadius="lg"
              bg={confirmacionColors.realizado}
            >
              <Stat.Label>{t("planningDashboard.kpi.done")}</Stat.Label>
              <Stat.ValueText>
                {kpi.realizado} (
                {kpi.total ? Math.round((kpi.realizado / kpi.total) * 100) : 0}
                %)
              </Stat.ValueText>
              <Stat.HelpText>{t("planningDashboard.kpi.status")}</Stat.HelpText>
            </Stat.Root>
          </Grid>

          {/* Asignaciones del día */}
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
                    <Table.ColumnHeader>
                      {t("planningDashboard.table.columns.service")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("planningDashboard.table.columns.zone")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("planningDashboard.table.columns.time")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("planningDashboard.table.columns.status")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("planningDashboard.table.columns.order")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="center">
                      {t("planningDashboard.table.columns.actions")}
                    </Table.ColumnHeader>
                  </Table.Row>
                </Table.Header>

                <Table.Body>
                  {asignacionesFiltradas.map((a) => (
                    <Table.Row key={a.id}>
                      <Table.Cell>
                        {servicioName(String(a.tipo_servicio_id))}
                      </Table.Cell>
                      <Table.Cell>{zonaName(String(a.zona_id))}</Table.Cell>
                      <Table.Cell>{String(a.hora_inicio).slice(0, 5)}</Table.Cell>
                      <Table.Cell>
                        <Box
                          px={2}
                          py={1}
                          bg={
                            confirmacionColors[a.estado_confirmacion ?? ""] ??
                            "gray.100"
                          }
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
                          {a.estado_confirmacion
                            ? t(`planningDashboard.status.${a.estado_confirmacion}`)
                            : ""}
                        </Box>
                      </Table.Cell>
                      <Table.Cell>
                        {!!(a as any).orden_codigo
                          ? String((a as any).orden_codigo)
                          : "-"}
                      </Table.Cell>
                      <Table.Cell>
                        <HStack gap={2} justify="center">
                          {!!(a as any).orden_id && (
                            <Button
                              size="xs"
                              onClick={() =>
                                navigate({
                                  to: "/$dominio/planning/orders/$id",
                                  params: {
                                    dominio: dominio!,
                                    id: String((a as any).orden_id),
                                  },
                                })
                              }
                              gap={2}
                            >
                              <FiEye />
                              {t("planningDashboard.buttons.viewOrder")}
                            </Button>
                          )}
                        </HStack>
                      </Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Root>

              {asignacionesFiltradas.length === 0 &&
                zonaFilter !== "__all__" &&
                isZonaCerrada && (
                  <Box
                    p={4}
                    border="1px solid var(--chakra-colors-yellow-200)"
                    bg="yellow.50"
                    borderRadius="lg"
                    mt={3}
                  >
                    <Text fontWeight="semibold">
                      {t("planningDashboard.table.noAssignmentsClosedZoneTitle", {
                        zone: zonaName(zonaFilter),
                        date: fecha,
                      })}
                    </Text>
                    <Text fontSize="sm" color="gray.700">
                      {t("planningDashboard.table.noAssignmentsClosedZoneDescription")}
                    </Text>
                  </Box>
                )}

              {asignacionesFiltradas.length === 0 &&
                !(zonaFilter !== "__all__" && isZonaCerrada) && (
                  <Box p={4}>
                    <Text color="gray.600">
                      {t("planningDashboard.table.noAssignments")}
                    </Text>
                  </Box>
                )}
            </Box>
          </Box>

          {/* Resumen por zona */}
          <Box
            borderWidth="1px"
            borderRadius="lg"
            bg="white"
            overflow="hidden"
            mb={6}
          >
            <Box px={4} py={3} borderBottomWidth="1px">
              <Heading size="md">
                {t("planningDashboard.summaryByZone.title", { date: fecha })}
              </Heading>
            </Box>
            <Box p={4} opacity={isPlaceholderData ? 0.6 : 1}>
              <Table.Root>
                <Table.Header>
                  <Table.Row>
                    <Table.ColumnHeader>
                      {t("planningDashboard.summaryByZone.columns.zone")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">
                      {t("planningDashboard.summaryByZone.columns.total")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">
                      {t("planningDashboard.summaryByZone.columns.pending")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">
                      {t("planningDashboard.summaryByZone.columns.confirmed")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">
                      {t("planningDashboard.summaryByZone.columns.done")}
                    </Table.ColumnHeader>
                  </Table.Row>
                </Table.Header>
                <Table.Body>
                  {resumenPorZona.map((z: any) => (
                    <Table.Row key={z.zonaLabel}>
                      <Table.Cell>
                        <Text fontWeight="semibold">{z.zonaLabel}</Text>
                      </Table.Cell>
                      <Table.Cell textAlign="right">{z.total}</Table.Cell>
                      <Table.Cell textAlign="right">{z.pendiente}</Table.Cell>
                      <Table.Cell textAlign="right">{z.confirmado}</Table.Cell>
                      <Table.Cell textAlign="right">{z.realizado}</Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Root>

              {resumenPorZona.length === 0 && (
                <Box p={4}>
                  <Text color="gray.600">
                    {t("planningDashboard.summaryByZone.noData")}
                  </Text>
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
