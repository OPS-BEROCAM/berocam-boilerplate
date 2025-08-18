// src/routes/$dominio/planning/availability.tsx
import { useMemo } from "react"
import {
  Box,
  Button,
  Container,
  Flex,
  Grid,
  GridItem,
  Heading,
  HStack,
  NativeSelect,
  Spinner,
  Stat,
  Text,
  useBreakpointValue,
} from "@chakra-ui/react"
import { createRoute, useNavigate } from "@tanstack/react-router"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { DominioLayoutRoute } from "../_layout"
import type { UserPublic } from "@/client"
import {
  DisponibilidadService,
  ServiciosService,
  ZonasGeograficasService,
} from "@/client"
import { Field } from "@/components/ui/field"
import { useForm, FormProvider } from "react-hook-form"
import { useDominio } from "@/hooks/useDominio"
import moment from "moment"
import "moment/locale/es"

type FiltroValues = {
  zona_id: string
  tipo_servicio_id: string
  fecha: string // YYYY-MM-DD
}

moment.locale("es")

export const DominioPlanningAvailabilityRoute = createRoute({
  path: "/planning/availability",
  getParentRoute: () => DominioLayoutRoute,
  component: PantallaDisponibilidad,
})

function PantallaDisponibilidad() {
  const dominio = useDominio()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const _currentUser = qc.getQueryData<UserPublic>(["currentUser"])

  const methods = useForm<FiltroValues>({
    mode: "onBlur",
    defaultValues: {
      zona_id: "",
      tipo_servicio_id: "",
      fecha: new Date().toISOString().slice(0, 10),
    },
  })
  const { watch, setValue } = methods
  const zonaId = watch("zona_id")
  const tipoServicioId = watch("tipo_servicio_id")
  const fecha = watch("fecha")

  // Catálogos
  const { data: zonas, isLoading: loadingZonas } = useQuery({
    queryKey: ["zonas"],
    queryFn: () => ZonasGeograficasService.zonasGeograficasListarZonas(),
    staleTime: 5 * 60_000,
  })
  const { data: servicios, isLoading: loadingServicios } = useQuery({
    queryKey: ["servicios"],
    queryFn: () => ServiciosService.serviciosListarServicios(),
    staleTime: 5 * 60_000,
  })

  const zonaOptions = useMemo(
    () => [{ id: "", descripcion: "Selecciona una zona" }, ...(zonas ?? []).map((z: any) => ({ id: String(z.id), descripcion: z.nombre }))],
    [zonas]
  )
  const servicioOptions = useMemo(
    () => [{ id: "", descripcion: "Selecciona un servicio" }, ...(servicios ?? []).map((s: any) => ({ id: String(s.id), descripcion: s.nombre }))],
    [servicios]
  )

  // Opciones de fecha (–15 a +45 días alrededor de la seleccionada)
  const fechaOptions = useMemo(() => {
    const center = moment(fecha || new Date().toISOString().slice(0, 10))
    const start = center.clone().subtract(15, "days")
    const end = center.clone().add(45, "days")
    const arr: { id: string; descripcion: string }[] = []
    const d = start.clone()
    while (d.isSameOrBefore(end)) {
      arr.push({
        id: d.format("YYYY-MM-DD"),
        descripcion: d.format("ddd D MMM YYYY"), // ej. "lun 18 ago 2025"
      })
      d.add(1, "day")
    }
    return arr
  }, [fecha])

  // Disponibilidad (consulta solo si hay filtros completos)
  const enabled = Boolean(zonaId && tipoServicioId && fecha)
  const { data, isLoading, isFetching, error, refetch } = useQuery({
    queryKey: ["disponibilidad", zonaId, tipoServicioId, fecha],
    enabled,
    queryFn: async () => {
      const method =
        (DisponibilidadService as any).disponibilidadConsultarDisponibilidad ??
        (DisponibilidadService as any).consultarDisponibilidad
      return method(zonaId, tipoServicioId, fecha) // ⚠️ Tres argumentos separados
    },
  })

  const slots: Array<{ hora_inicio: string; hora_fin: string; estado: "valido" | "advertencia" | string }> =
    data?.disponibilidad ?? []

  const total = slots.length
  const totalValido = slots.filter(s => s.estado === "valido").length
  const totalAdvertencia = slots.filter(s => s.estado === "advertencia").length

  const cols = useBreakpointValue({ base: 2, sm: 3, md: 4, lg: 6, xl: 8 }) ?? 4

  const estadoColors: Record<string, string> = {
    valido: "#10b981",       // verde
    advertencia: "#f59e0b",  // ámbar
  }

  const openCreateAt = (horaHHmm: string) => {
    navigate({
      to: "/$dominio/planning/new",
      params: { dominio: dominio! },
      search: {
        fecha, hora: horaHHmm, zonaId: zonaId, tipoServicioId: tipoServicioId,
      },
    })
  }

  const clearFilters = () => {
    methods.setValue("zona_id", "")
    methods.setValue("tipo_servicio_id", "")
    methods.setValue("fecha", new Date().toISOString().slice(0, 10))
  }

  return (
    <Container maxW="full" py={6}>
      <Heading size="lg" mb={2}>Disponibilidad</Heading>
      <Text mb={4}>Consulta de horas disponibles por fecha, zona y servicio.</Text>

      <FormProvider {...methods}>
        {/* Filtros en una sola línea con scroll horizontal si no caben */}
        <Box overflowX="auto" mb={4}>
          <HStack gap={3} align="end" wrap="nowrap" minW="max-content" pr={2}>
            {/* ZONA */}
            <Field required label="Zona">
              {loadingZonas ? (
                <Flex justify="center" minW="260px"><Spinner /></Flex>
              ) : (
                <Box minW="260px">
                  <NativeSelect.Root size="md">
                    <NativeSelect.Field
                      value={zonaId ?? ""}
                      onChange={(e) => setValue("zona_id", e.target.value)}
                      aria-required
                    >
                      {zonaOptions.map(o => (
                        <option key={o.id} value={o.id}>{o.descripcion}</option>
                      ))}
                    </NativeSelect.Field>
                    <NativeSelect.Indicator />
                  </NativeSelect.Root>
                </Box>
              )}
            </Field>

            {/* TIPO DE SERVICIO */}
            <Field required label="Tipo de servicio">
              {loadingServicios ? (
                <Flex justify="center" minW="260px"><Spinner /></Flex>
              ) : (
                <Box minW="260px">
                  <NativeSelect.Root size="md">
                    <NativeSelect.Field
                      value={tipoServicioId ?? ""}
                      onChange={(e) => setValue("tipo_servicio_id", e.target.value)}
                      aria-required
                    >
                      {servicioOptions.map(o => (
                        <option key={o.id} value={o.id}>{o.descripcion}</option>
                      ))}
                    </NativeSelect.Field>
                    <NativeSelect.Indicator />
                  </NativeSelect.Root>
                </Box>
              )}
            </Field>

            {/* FECHA */}
            <Field required label="Fecha">
              <Box minW="180px">
                <input
                  type="date"
                  value={fecha}
                  onChange={(e) => setValue("fecha", e.target.value)}
                  style={{ padding: 8, borderRadius: 6, border: "1px solid var(--chakra-colors-border)", width: "100%" }}
                />
              </Box>
            </Field>

            <Button onClick={() => refetch()} disabled={!enabled} loading={isFetching}>
              Refrescar
            </Button>

            <Button variant="subtle" onClick={clearFilters}>
              Limpiar filtros
            </Button>
          </HStack>
        </Box>
      </FormProvider>

      {/* Leyenda */}
      <HStack gap={6} mb={4} wrap="wrap">
        <Flex align="center" gap={2}>
          <Box w="14px" h="14px" bg={estadoColors.valido} borderRadius="2px" />
          <Text fontSize="sm">Válido</Text>
        </Flex>
        <Flex align="center" gap={2}>
          <Box w="14px" h="14px" bg={estadoColors.advertencia} borderRadius="2px" />
          <Text fontSize="sm">Advertencia</Text>
        </Flex>
      </HStack>

      {/* KPIs */}
      <Grid templateColumns={{ base: "repeat(1, 1fr)", sm: "repeat(3, 1fr)" }} gap={4} mb={4}>
        <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg">
          <Stat.Label>Total slots</Stat.Label>
          <Stat.ValueText>{enabled ? total : "-"}</Stat.ValueText>
          <Stat.HelpText>{fecha || "-"}</Stat.HelpText>
        </Stat.Root>
        <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg">
          <Stat.Label>Válidos</Stat.Label>
          <Stat.ValueText>{enabled ? totalValido : "-"}</Stat.ValueText>
          <Stat.HelpText>Disponibles sin conflictos</Stat.HelpText>
        </Stat.Root>
        <Stat.Root border="1px solid var(--chakra-colors-border)" p={3} borderRadius="lg">
          <Stat.Label>Advertencias</Stat.Label>
          <Stat.ValueText>{enabled ? totalAdvertencia : "-"}</Stat.ValueText>
          <Stat.HelpText>Revisar antes de asignar</Stat.HelpText>
        </Stat.Root>
      </Grid>

      {/* Estado de carga/errores */}
      {!enabled ? (
        <Box border="1px dashed var(--chakra-colors-border)" p={6} borderRadius="lg">
          Selecciona zona, tipo de servicio y fecha para ver la disponibilidad.
        </Box>
      ) : isLoading ? (
        <Flex justify="center" py={10}><Spinner size="lg" /></Flex>
      ) : error ? (
        <Box border="1px solid var(--chakra-colors-red-200)" p={4} borderRadius="lg" bg="red.50">
          <Text fontWeight="bold" mb={1}>Error obteniendo disponibilidad</Text>
          <Text fontSize="sm">{(error as any)?.message ?? "Intenta de nuevo más tarde."}</Text>
        </Box>
      ) : slots.length === 0 ? (
        <Box border="1px solid var(--chakra-colors-border)" p={6} borderRadius="lg">
          No hay horas disponibles para los filtros seleccionados.
        </Box>
      ) : (
        <>
          {/* Grilla de horas */}
          <Grid templateColumns={`repeat(${cols}, minmax(0, 1fr))`} gap={3}>
            {slots.map((b, idx) => {
              const color = estadoColors[b.estado] ?? "#d1d5db"
              return (
                <GridItem key={`${b.hora_inicio}-${idx}`}>
                  <Box
                    border="1px solid var(--chakra-colors-border)"
                    borderRadius="lg"
                    p={3}
                    cursor="pointer"
                    _hover={{ transform: "translateY(-1px)", boxShadow: "sm" }}
                    onClick={() => openCreateAt(b.hora_inicio)}
                  >
                    <Flex justify="space-between" align="center" mb={1}>
                      <Text fontWeight="bold" fontSize="md">{b.hora_inicio}</Text>
                      <Box w="10px" h="10px" borderRadius="full" bg={color} />
                    </Flex>
                    <Text fontSize="sm" color="fg.muted">
                      hasta {b.hora_fin} • {b.estado}
                    </Text>
                  </Box>
                </GridItem>
              )
            })}
          </Grid>

          {/* CTA rápida */}
          <Flex justify="flex-end" mt={4}>
            <Button
              variant="subtle"
              onClick={() =>
                navigate({
                  to: "/$dominio/planning/calendar",
                  params: { dominio: dominio! },
                })
              }
            >
              Ir al calendario
            </Button>
          </Flex>
        </>
      )}
    </Container>
  )
}

export default PantallaDisponibilidad
