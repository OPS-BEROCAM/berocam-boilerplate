// =============================
// src/routes/$dominio/planning/orders/index.tsx
// Lista de Órdenes + filtros
// =============================
import { createRoute, useNavigate, redirect } from "@tanstack/react-router"
import { DominioLayoutRoute } from "../../_layout"
import React, { useMemo, useState } from "react"
import { useQuery } from "@tanstack/react-query"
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
  Input,
  Popover,
  Icon,
  Dialog,
} from "@chakra-ui/react"
import {
  FiSearch,
  FiChevronDown,
  FiEye,
  FiPlusCircle,
  FiFilePlus,
  FiRefreshCcw,
  FiXCircle,
  FiEyeOff,
} from "react-icons/fi"
import { OrdenServicioService, ServiciosService, type UserPublic } from "@/client"
import { useDominio } from "@/hooks/useDominio"
import { useTranslation } from "react-i18next"
import { RouteTemplate, isRouteAllowedForRole, mapRawRole, getHomeRouteForRole, } from "@/security/rolePermissions"
import AssignmentModal from "../AssignmentModal"


export const DominioPlanningOrdersListRoute = createRoute({
  path: "/planning/orders",
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
      const qc = context.queryClient
      const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
      const role = mapRawRole(currentUser?.role_name)
  
      if (!isRouteAllowedForRole(role, RouteTemplate.PLANNING_ORDERS)) {
        const to = getHomeRouteForRole(role)
        throw redirect({
          to,
          params: { dominio: params.dominio },
          replace: true,
        })
      }
    },
  component: OrdersListPage,
})

// === Colores para estado de ORDEN (estilo dashboard) ===
const orderEstadoColors: Record<string, string> = {
  pendiente: "#fef3c7",
  confirmada: "#d1fae5",
  reagendada: "#e0f2fe",
  cancelada: "#fee2e2",
  finalizada: "#e0e7ff",
}
const capitalize = (s?: string) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "")

// ======= SearchableSelect (con textos truncados) =======
type Opt = { id: string; descripcion: string; searchableText?: string }

function SearchableSelect({
  label,
  placeholder,
  options,
  value,
  onChange,
  minW = "150px",
  disabled = false,
  isLoading = false,
}: {
  label?: string
  placeholder?: string
  options: Opt[]
  value: string
  onChange: (id: string) => void
  minW?: string | number
  disabled?: boolean
  isLoading?: boolean
}) {
  const { t } = useTranslation("$dominio")

  const [query, setQuery] = useState("")
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return options
    return options.filter((o) => {
      const tText = (o.searchableText ?? o.descripcion ?? "").toLowerCase()
      return tText.includes(q)
    })
  }, [query, options])

  const selectedLabel = useMemo(
    () =>
      options.find((o) => String(o.id) === String(value))?.descripcion ?? "",
    [options, value],
  )

  const effectivePlaceholder =
    placeholder ?? t("planningOrdersIndex.searchableSelect.placeholder")

  return (
    <Box minW={minW} w="100%" whiteSpace="normal" overflow="hidden">
      {label ? (
        <Text mb={1} color="gray.600" fontSize="sm">
          {label}
        </Text>
      ) : null}

      <Popover.Root>
        <Popover.Trigger disabled={disabled}>
          <Button
            variant="outline"
            size="sm"
            w="full"
            disabled={disabled}
            loading={isLoading}
          >
            <HStack w="full" justify="space-between">
              <Text
                color={selectedLabel ? "inherit" : "gray.500"}
                css={{
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                  display: "block",
                  maxWidth: "calc(100% - 18px)",
                }}
                title={selectedLabel || effectivePlaceholder}
              >
                {selectedLabel || effectivePlaceholder}
              </Text>
              <Icon as={FiChevronDown} />
            </HStack>
          </Button>
        </Popover.Trigger>

        <Popover.Positioner>
          <Popover.Content w={{ base: "xs", sm: "sm", md: "md" }}>
            <Popover.Body>
              <HStack mb={2}>
                <Input
                  size="sm"
                  placeholder={t(
                    "planningOrdersIndex.searchableSelect.searchPlaceholder",
                  )}
                  value={query}
                  onChange={(e) => setQuery(e.currentTarget.value)}
                />
              </HStack>

              <Box maxH="240px" overflowY="auto" pr={1}>
                {filtered.length === 0 ? (
                  <Text color="gray.500" fontSize="sm">
                    {t("planningOrdersIndex.searchableSelect.noResults")}
                  </Text>
                ) : (
                  filtered.map((opt) => (
                    <Popover.CloseTrigger key={opt.id} asChild>
                      <Button
                        variant="ghost"
                        size="sm"
                        w="full"
                        justifyContent="flex-start"
                        onClick={() => onChange(opt.id)}
                      >
                        <HStack gap={2}>
                          <Box
                            w="10px"
                            h="10px"
                            borderRadius="full"
                            borderWidth="1px"
                            borderColor="gray.300"
                            bg={
                              String(opt.id) === String(value)
                                ? "gray.700"
                                : "transparent"
                            }
                          />
                          <Text
                            overflow="hidden"
                            textOverflow="ellipsis"
                            whiteSpace="nowrap"
                          >
                            {opt.descripcion}
                          </Text>
                        </HStack>
                      </Button>
                    </Popover.CloseTrigger>
                  ))
                )}
              </Box>

              <HStack mt={3} justify="space-between">
                <Button
                  size="xs"
                  variant="ghost"
                  onClick={() => {
                    onChange("")
                    setQuery("")
                  }}
                >
                  {t("planningOrdersIndex.searchableSelect.clear")}
                </Button>
                <Popover.CloseTrigger asChild>
                  <Button size="xs" variant="subtle">
                    {t("planningOrdersIndex.searchableSelect.done")}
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

// ======= Helpers cuenta facturación =======
function tipoBonito(
  tipo: string | undefined,
  t: (key: string) => string,
) {
  const tt = String(tipo || "").toLowerCase()
  if (tt === "persona") return t("planningOrdersIndex.billingAccount.person")
  if (tt === "empresa") return t("planningOrdersIndex.billingAccount.company")
  return capitalize(tipo || "—")
}
function cuentaFacturacionNodeYTexto(
  c: any,
  t: (key: string) => string,
) {
  const tipoRaw = c?.tipo_cuenta
  const tipoFmt = tipoBonito(tipoRaw, t)
  const nombre = String(c?.nombre ?? "").trim() || "—"
  const ap1 = String(c?.apellido_1 ?? "").trim()
  const ap2 = String(c?.apellido_2 ?? "").trim()
  const doc = String(c?.numero_documento ?? "").trim()
  const isPersona = String(tipoRaw || "").toLowerCase() === "persona"
  const isEmpresa = String(tipoRaw || "").toLowerCase() === "empresa"
  const extra = isPersona
    ? [ap1, ap2].filter(Boolean).join(" ")
    : isEmpresa
    ? doc
    : ""

  const texto = `${tipoFmt} - ${nombre}${extra ? ` ${extra}` : ""}`
  const node = (
    <>
      <Text as="span" fontWeight="bold">
        {tipoFmt}
      </Text>
      {` - ${nombre}${extra ? ` ${extra}` : ""}`}
    </>
  )
  return { node, texto }
}

// ======= formato completo de dirección =======
function formatDireccion(d?: any): string {
  if (!d) return "—"
  const calleNum = [
    d?.calle,
    d?.numero_calle != null && d?.numero_calle !== ""
      ? String(d.numero_calle)
      : "",
  ]
    .filter(Boolean)
    .join(" ")
  const parts = [
    calleNum,
    d?.referencia,
    d?.sector,
    d?.poblacion,
    d?.provincia,
    d?.codigo_postal,
  ]
    .map((x) => (x ?? "").toString().trim())
    .filter(Boolean)

  // Si no hay ningún campo, caer a etiqueta o guion.
  return parts.length
    ? parts.join(", ")
    : String(d?.etiqueta ?? "").trim() || "—"
}

// ======= Filtros =======
type FiltersDraft = {
  q: string
  estado: string
  servicioId: string
  fromDate: string
  toDate: string
}

const DEFAULT_FILTERS: FiltersDraft = {
  q: "",
  estado: "",
  servicioId: "",
  fromDate: "",
  toDate: "",
}

/* ===== Barra de filtros (estilo monitor) ===== */
const OrdersFilterBar = React.memo(function OrdersFilterBar({
  value,
  onChange,
  onSubmit,
  onReset,
  isOpen,
  serviciosOptions,
  estadosOptions,
}: {
  value: FiltersDraft
  onChange: (f: FiltersDraft) => void
  onSubmit: () => void
  onReset: () => void
  isOpen: boolean
  serviciosOptions: Opt[]
  estadosOptions: Opt[]
}) {
  const { t } = useTranslation("$dominio")

  if (!isOpen) return null
  const v = value

  return (
    <Box
      display="grid"
      /* Desktop:
         [Buscar(300) | Desde(130) | Hasta(130) | Servicio(flex) | Estado(140) | Acciones(ajustado)]
         En móvil se apila. */
      gridTemplateColumns={{
        base: "1fr",
        md: "300px 130px 130px minmax(180px,1fr) 140px max-content",
      }}
      gap={3}
      alignItems="end"
    >
      {/* Buscar (máx 300px) */}
      <Box maxW="300px" w="100%" overflow="hidden">
        <Text mb={1} color="gray.600" fontSize="sm">
          {t("planningOrdersIndex.filters.search.label")}
        </Text>
        <Box position="relative">
          <Box
            position="absolute"
            left="10px"
            top="50%"
            transform="translateY(-50%)"
            pointerEvents="none"
          />
          <Input
            placeholder={t("planningOrdersIndex.filters.search.placeholder")}
            value={v.q}
            onChange={(e) =>
              onChange({ ...v, q: e.currentTarget.value })
            }
            size="sm"
            borderColor="gray.300"
            autoComplete="off"
          />
        </Box>
      </Box>

      {/* Desde (fecha) */}
      <Box maxW="130px" w="100%">
        <Text mb={1} color="gray.600" fontSize="sm">
          {t("planningOrdersIndex.filters.fromDate")}
        </Text>
        <Input
          type="date"
          value={v.fromDate}
          onChange={(e) =>
            onChange({ ...v, fromDate: e.currentTarget.value })
          }
          size="sm"
          borderColor="gray.300"
        />
      </Box>

      {/* Hasta (fecha) */}
      <Box maxW="130px" w="100%">
        <Text mb={1} color="gray.600" fontSize="sm">
          {t("planningOrdersIndex.filters.toDate")}
        </Text>
        <Input
          type="date"
          value={v.toDate}
          onChange={(e) =>
            onChange({ ...v, toDate: e.currentTarget.value })
          }
          size="sm"
          borderColor="gray.300"
        />
      </Box>

      {/* Servicio (se expande hasta Estado) */}
      <Box minW="180px" w="100%" overflow="hidden">
        <SearchableSelect
          label={t("planningOrdersIndex.filters.service.label")}
          options={serviciosOptions}
          value={v.servicioId}
          onChange={(id) => onChange({ ...v, servicioId: id })}
          minW="180px"
        />
      </Box>

      {/* Estado */}
      <Box minW="140px" w="100%" overflow="hidden">
        <SearchableSelect
          label={t("planningOrdersIndex.filters.status.label")}
          options={estadosOptions}
          value={v.estado}
          onChange={(id) => onChange({ ...v, estado: id })}
          minW="140px"
        />
      </Box>

      {/* Acciones (pegadas a Estado y sin romper línea) */}
      <HStack gap={2} justifySelf="end" whiteSpace="nowrap">
        <Button size="sm" variant="solid" onClick={onSubmit}>
          <HStack gap={2}>
            <Icon as={FiSearch} />
            <span>{t("planningOrdersIndex.filters.actions.search")}</span>
          </HStack>
        </Button>
        <Button size="sm" variant="ghost" onClick={onReset}>
          <HStack gap={2}>
            <Icon as={FiXCircle} />
            <span>{t("planningOrdersIndex.filters.actions.reset")}</span>
          </HStack>
        </Button>
      </HStack>
    </Box>
  )
})

function OrdersListPage() {
  const dominio = useDominio()
  const navigate = useNavigate()
  const { t } = useTranslation("$dominio")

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

  // ====== Filtros: draft vs applied (estables) ======
  const [filtersOpen, setFiltersOpen] = useState(true)
  const [draft, setDraft] = useState<FiltersDraft>(DEFAULT_FILTERS)
  const [applied, setApplied] = useState<FiltersDraft>(DEFAULT_FILTERS)
  const [assignModalOpen, setAssignModalOpen] = useState(false)
  const [assignOrderId, setAssignOrderId] = useState<string>("")

  const estadosOptions: Opt[] = useMemo(
    () => [
      {
        id: "",
        descripcion: t("planningOrdersIndex.filters.status.all"),
      },
      {
        id: "pendiente",
        descripcion: t("planningOrdersIndex.status.pendiente"),
      },
      {
        id: "confirmada",
        descripcion: t("planningOrdersIndex.status.confirmada"),
      },
      {
        id: "cancelada",
        descripcion: t("planningOrdersIndex.status.cancelada"),
      },
      {
        id: "finalizada",
        descripcion: t("planningOrdersIndex.status.finalizada"),
      },
    ],
    [t],
  )

  const serviciosOptions: Opt[] = useMemo(
    () => [
      {
        id: "",
        descripcion: t("planningOrdersIndex.filters.service.all"),
      },
      ...((servicios ?? []) as any[]).map((s: any) => ({
        id: String(s.id),
        descripcion: s.nombre ?? String(s.id),
      })),
    ],
    [servicios, t],
  )

  // ====== Helpers fecha/hora sobre fecha_creacion ======
  const toCreationTs = (o: any) => {
    const raw = o?.fecha_creacion
    if (!raw) return { ts: 0, hhmm: "" }
    const s = String(raw)
    const norm = s.length > 24 ? s.slice(0, 23) : s
    const tNum = Date.parse(norm)
    const hhmm = s.slice(11, 16) || ""
    return { ts: Number.isNaN(tNum) ? 0 : tNum, hhmm }
  }

  const statusLabel = (estado?: string | null) =>
    estado
      ? t(`planningOrdersIndex.status.${estado}`, capitalize(estado))
      : ""

  // ====== Filtrado cuenta-side ======
  const ordenesFiltradas = useMemo(() => {
    const list = ((ordenes ?? []) as any[]).slice()

    const q = (applied.q || "").toLowerCase().trim()
    const estado = applied.estado
    const servicioId = applied.servicioId
    const fromD = applied.fromDate
      ? new Date(`${applied.fromDate}T00:00:00`).getTime()
      : undefined
    const toD = applied.toDate
      ? new Date(`${applied.toDate}T23:59:59`).getTime()
      : undefined

    const keep = (o: any) => {
      // unificado: orden, cuenta (formateada), dirección
      if (q) {
        const codigoText = String(o.codigo ?? "").toLowerCase()
        const dirText = formatDireccion(o?.direccion).toLowerCase()
        const { texto: cuentaText } = cuentaFacturacionNodeYTexto(
          o?.cuenta ?? {},
          t,
        )
        const hay =
          codigoText.includes(q) ||
          dirText.includes(q) ||
          cuentaText.toLowerCase().includes(q)
        if (!hay) return false
      }

      if (estado && o.estado !== estado) return false

      if (servicioId) {
        const ids = (o.detalles ?? []).map((d: any) =>
          String(d.servicio_id),
        )
        if (!ids.includes(servicioId)) return false
      }

      // rango fecha
      const { ts } = toCreationTs(o)
      if (fromD !== undefined && ts < fromD) return false
      if (toD !== undefined && ts > toD) return false
      return true
    }

    const out = list.filter(keep)
    out.sort((a, b) => toCreationTs(b).ts - toCreationTs(a).ts)
    return out
  }, [ordenes, applied, t])

  const applyFilters = () => setApplied(draft)
  const resetFilters = () => {
    setDraft(DEFAULT_FILTERS)
    setApplied(DEFAULT_FILTERS)
  }

  return (
    <Container maxW="full" pb={6}>
      <HStack justify="space-between" mb={2}>
        <Heading size="lg">
          {t("planningOrdersIndex.title")}
        </Heading>
        <Button
          size="sm"
          variant="ghost"
          onClick={() => setFiltersOpen((v) => !v)}
        >
          <HStack gap={2}>
            <Icon as={filtersOpen ? FiEyeOff : FiEye} />
            <span>
              {filtersOpen
                ? t("planningOrdersIndex.filters.toggle.hide")
                : t("planningOrdersIndex.filters.toggle.show")}
            </span>
          </HStack>
        </Button>
      </HStack>
      <Text mb={4}>
        {t("planningOrdersIndex.description")}
      </Text>

      <Box mb={4} borderWidth="1px" borderRadius="lg" p={3} bg="white">
        <OrdersFilterBar
          value={draft}
          onChange={setDraft}
          onSubmit={applyFilters}
          onReset={resetFilters}
          isOpen={filtersOpen}
          serviciosOptions={serviciosOptions}
          estadosOptions={estadosOptions}
        />
      </Box>

      {/* Acciones secundarias */}
      <HStack gap={2} mb={3} wrap="wrap">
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
        >
          <HStack gap={2}>
            <Icon as={FiFilePlus} />
            <span>{t("planningOrdersIndex.actions.newOrder")}</span>
          </HStack>
        </Button>
        <Button onClick={() => refetch()} loading={isFetching}>
          <HStack gap={2}>
            <Icon as={FiRefreshCcw} />
            <span>{t("planningOrdersIndex.actions.refresh")}</span>
          </HStack>
        </Button>
      </HStack>

      {isLoading ? (
        <Flex justify="center" py={10}>
          <Spinner size="lg" />
        </Flex>
      ) : error ? (
        <Box borderWidth="1px" p={4} borderRadius="lg" bg="red.50">
          {t("planningOrdersIndex.error.loading")}
        </Box>
      ) : (
        <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden">
          <Table.Root>
            <Table.Header>
              <Table.Row>
                <Table.ColumnHeader>
                  {t("planningOrdersIndex.table.columns.order")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {
                    t(
                      "planningOrdersIndex.table.columns.billingAccount",
                    )
                  }
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("planningOrdersIndex.table.columns.address")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {
                    t(
                      "planningOrdersIndex.table.columns.creationDateTime",
                    )
                  }
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("planningOrdersIndex.table.columns.services")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("planningOrdersIndex.table.columns.status")}
                </Table.ColumnHeader>
                <Table.ColumnHeader textAlign="left">
                  {t("planningOrdersIndex.table.columns.actions")}
                </Table.ColumnHeader>
              </Table.Row>
            </Table.Header>
            <Table.Body>
              {ordenesFiltradas.map((o: any) => {
                const codigo = o.codigo
                const fecha = o.fecha_creacion?.slice(0, 10)
                const hora = o.fecha_creacion?.slice(11, 16) ?? ""
                const serviciosIds = (o.detalles ?? []).map((d: any) =>
                  String(d.servicio_id),
                )
                const { node: cuentaNode } = cuentaFacturacionNodeYTexto(
                  o?.cuenta ?? {},
                  t,
                )

                return (
                  <Table.Row
                    key={o.id}
                    _hover={{ bg: "gray.50" }}
                  >
                    <Table.Cell>
                      <Text
                        fontWeight="semibold"
                        whiteSpace="nowrap"
                      >
                        {codigo}
                      </Text>
                    </Table.Cell>
                    <Table.Cell>{cuentaNode}</Table.Cell>
                    <Table.Cell>
                      {formatDireccion(o?.direccion)}
                    </Table.Cell>
                    <Table.Cell>
                      {fecha}
                      {hora ? ` · ${hora}` : ""}
                    </Table.Cell>
                    <Table.Cell>
                      <HStack gap={2} wrap="wrap">
                        {serviciosIds.map((sid: string) => (
                          <Tag.Root key={sid} size="sm" variant="subtle">
                            {((servicios ?? []) as any[]).find(
                              (s: any) => String(s.id) === sid,
                            )?.nombre ??
                              sid.slice(0, 6)}
                          </Tag.Root>
                        ))}
                      </HStack>
                    </Table.Cell>

                    {/* Estado con etiqueta de color */}
                    <Table.Cell>
                      <Box
                        px={2}
                        py={1}
                        bg={orderEstadoColors[o.estado] ?? "gray.100"}
                        border="1px solid"
                        borderColor="gray.300"
                        borderRadius="md"
                        boxShadow="xs"
                        fontSize="xs"
                        fontWeight="semibold"
                        display="inline-block"
                        minW="100px"
                        textAlign="center"
                      >
                        {statusLabel(o.estado)}
                      </Box>
                    </Table.Cell>

                    <Table.Cell textAlign="left">
                      <HStack justify="left" gap={2}>
                        <Button
                          size="sm"
                          variant="subtle"
                          onClick={() =>
                            navigate({
                              to: "/$dominio/planning/orders/$id",
                              params: {
                                dominio: dominio!,
                                id: String(o.id),
                              },
                            })
                          }
                        >
                          <HStack gap={2}>
                            <Icon as={FiEye} />
                            <span>
                              {
                                t(
                                  "planningOrdersIndex.table.actions.view",
                                )
                              }
                            </span>
                          </HStack>
                        </Button>

                        <Button
                          size="sm"
                          onClick={() => {
                            setAssignOrderId(String(o.id))
                            setAssignModalOpen(true)
                          }}
                        >
                          <HStack gap={2}>
                            <Icon as={FiPlusCircle} />
                            <span>
                              {
                                t(
                                  "planningOrdersIndex.table.actions.execute",
                                )
                              }
                            </span>
                          </HStack>
                        </Button>
                      </HStack>
                    </Table.Cell>
                  </Table.Row>
                )
              })}
            </Table.Body>
          </Table.Root>
          {(ordenesFiltradas ?? []).length === 0 && (
            <Box p={4}>
              <Text color="gray.600">
                {t("planningOrdersIndex.table.empty")}
              </Text>
            </Box>
          )}

          <AssignmentModal
            isOpen={assignModalOpen}
            onClose={() => {
              setAssignModalOpen(false)
              setAssignOrderId("")
            }}
            orderId={assignOrderId || undefined}
            onSuccess={() => {
              setAssignModalOpen(false)
              setAssignOrderId("")
              refetch()
            }}
          />
        </Box>
      )}
    </Container>
  )
}

export default OrdersListPage
