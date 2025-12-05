// src/routes/$dominio/cuotas.tsx
import { createFileRoute } from "@tanstack/react-router"

export const Route = createFileRoute("/$dominio/cuotas")({
  component: () => <div>Hello /$dominio/cuotas!</div>,
})

import React, { useMemo, useState } from "react"
import { createRoute, redirect } from "@tanstack/react-router"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"

import {
  Box,
  Button,
  Container,
  Flex,
  Heading,
  HStack,
  VStack,
  Input,
  Table,
  Text,
  Spinner,
  Dialog,
  Popover,
  Icon,
} from "@chakra-ui/react"
import {
  FiSearch,
  FiChevronDown,
  FiXCircle,
  FiEyeOff,
  FiEye,
  FiRefreshCcw,
  FiFilePlus,
  FiCheckCircle,
} from "react-icons/fi"
import { DominioLayoutRoute } from "./_layout"
import {
  CuotasService,
  DireccionClienteService,
  ClientesService,
  type CuotaRead,
  type DireccionClienteRead,
  type ClienteOut,
  EstadoCuota,
  TipoPagoCuota,
  type UserPublic,
} from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { useTranslation } from "react-i18next"
import { RouteTemplate, isRouteAllowedForRole, mapRawRole, getHomeRouteForRole, } from "@/security/rolePermissions"


export const DominioCuotasRoute = createRoute({
  path: "/cuotas",
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
      const qc = context.queryClient
      const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
      const role = mapRawRole(currentUser?.role_name)
      if (!isRouteAllowedForRole(role, RouteTemplate.CUOTAS)) {
        const to = getHomeRouteForRole(role)
        throw redirect({
          to,
          params: { dominio: params.dominio },
          replace: true,
        })
      }
    },
  component: CuotasPage,
})

// ===== Helpers =====

// formato completo de dirección (similar a accesos)
function formatDireccion(d?: DireccionClienteRead | null): string {
  if (!d) return "—"
  const calleNum = [
    d.calle,
    d.numero_calle != null && d.numero_calle !== 0 ? String(d.numero_calle) : "",
  ]
    .filter(Boolean)
    .join(" ")

  const parts = [
    calleNum,
    d.referencia,
    d.sector,
    d.poblacion,
    d.provincia,
    d.codigo_postal,
  ]
    .map((x) => (x ?? "").toString().trim())
    .filter(Boolean)

  return parts.length ? parts.join(", ") : (String(d.etiqueta ?? "").trim() || "—")
}

const capitalize = (s?: string) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "")

const formatMoney = (v?: number | null) => {
  if (v == null) return "0,00 €"
  try {
    return new Intl.NumberFormat("es-ES", {
      style: "currency",
      currency: "EUR",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(v)
  } catch {
    return `${v} €`
  }
}

// ====== SearchableSelect genérico ======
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
      const text = (o.searchableText ?? o.descripcion ?? "").toLowerCase()
      return text.includes(q)
    })
  }, [query, options])

  const selectedLabel = useMemo(
    () => options.find((o) => String(o.id) === String(value))?.descripcion ?? "",
    [options, value]
  )

  const finalPlaceholder =
    placeholder ?? t("cuotas.searchableSelect.placeholder")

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
                title={selectedLabel || finalPlaceholder}
              >
                {selectedLabel || finalPlaceholder}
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
                  placeholder={t("cuotas.searchableSelect.searchPlaceholder")}
                  value={query}
                  onChange={(e) => setQuery(e.currentTarget.value)}
                />
              </HStack>

              <Box maxH="240px" overflowY="auto" pr={1}>
                {filtered.length === 0 ? (
                  <Text color="gray.500" fontSize="sm">
                    {t("cuotas.searchableSelect.empty")}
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
                  {t("cuotas.searchableSelect.clear")}
                </Button>
                <Popover.CloseTrigger asChild>
                  <Button size="xs" variant="subtle">
                    {t("cuotas.searchableSelect.done")}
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

// ====== Filtros (draft/applied) ======
type FiltersDraft = {
  q: string
  estado_pago: string
  direccion_id: string
  anio: string
  mes: string
}

const DEFAULT_FILTERS: FiltersDraft = {
  q: "",
  estado_pago: "",
  direccion_id: "",
  anio: "",
  mes: "",
}

/* ===== Barra de filtros ===== */
const CuotasFilterBar = React.memo(function CuotasFilterBar({
  value,
  onChange,
  onSubmit,
  onReset,
  isOpen,
  direccionesOptions,
  estadosOptions,
}: {
  value: FiltersDraft
  onChange: (f: FiltersDraft) => void
  onSubmit: () => void
  onReset: () => void
  isOpen: boolean
  direccionesOptions: Opt[]
  estadosOptions: Opt[]
}) {
  const { t } = useTranslation("$dominio")

  if (!isOpen) return null
  const v = value

  return (
    <Box>
      <Box
        display="grid"
        gridTemplateColumns={{
          base: "1fr",
          md: "260px 160px 120px 220px 220px",
        }}
        gap={3}
        alignItems="end"
      >
        {/* Buscar */}
        <Box maxW="260px" w="100%" overflow="hidden">
          <Text mb={1} color="gray.600" fontSize="sm">
            {t("cuotas.filters.search.label")}
          </Text>
          <Input
            placeholder={t("cuotas.filters.search.placeholder")}
            value={v.q}
            onChange={(e) => onChange({ ...v, q: e.currentTarget.value })}
            size="sm"
            borderColor="gray.300"
            autoComplete="off"
          />
        </Box>

        {/* Año */}
        <Box maxW="160px" w="100%">
          <Text mb={1} color="gray.600" fontSize="sm">
            {t("cuotas.filters.year")}
          </Text>
          <Input
            type="number"
            value={v.anio}
            onChange={(e) => onChange({ ...v, anio: e.currentTarget.value })}
            size="sm"
            borderColor="gray.300"
          />
        </Box>

        {/* Mes */}
        <Box maxW="120px" w="100%">
          <Text mb={1} color="gray.600" fontSize="sm">
            {t("cuotas.filters.month")}
          </Text>
          <Input
            type="number"
            min={1}
            max={12}
            value={v.mes}
            onChange={(e) => onChange({ ...v, mes: e.currentTarget.value })}
            size="sm"
            borderColor="gray.300"
          />
        </Box>

        {/* Dirección */}
        <Box maxW="220px" w="100%" overflow="hidden">
          <SearchableSelect
            label={t("cuotas.filters.address")}
            options={direccionesOptions}
            value={v.direccion_id}
            onChange={(id) => onChange({ ...v, direccion_id: id })}
            minW="220px"
          />
        </Box>

        {/* Estado pago */}
        <Box maxW="220px" w="100%" overflow="hidden">
          <SearchableSelect
            label={t("cuotas.filters.paymentStatus")}
            options={estadosOptions}
            value={v.estado_pago}
            onChange={(id) => onChange({ ...v, estado_pago: id })}
            minW="220px"
          />
        </Box>
      </Box>

      {/* Botones debajo */}
      <HStack mt={3} gap={2} justify="flex-end">
        <Button size="sm" variant="solid" onClick={onSubmit}>
          <HStack gap={2}>
            <Icon as={FiSearch} />
            <span>{t("cuotas.filters.searchButton")}</span>
          </HStack>
        </Button>
        <Button size="sm" variant="ghost" onClick={onReset}>
          <HStack gap={2}>
            <Icon as={FiXCircle} />
            <span>{t("cuotas.filters.clearButton")}</span>
          </HStack>
        </Button>
      </HStack>
    </Box>
  )
})

// Colores para estado de cuota
const cuotaEstadoColors: Record<string, string> = {
  pendiente: "#fef3c7",
  pagada: "#d1fae5",
  impagada: "#fee2e2",
  anulada: "#e5e7eb",
}

// ===== Confirmación de marcar pagada =====
function MarcarPagadaDialog({
  open,
  cuota,
  onConfirm,
  onClose,
  loading,
}: {
  open: boolean
  cuota: CuotaRead | null
  onConfirm: () => void
  onClose: () => void
  loading?: boolean
}) {
  const { t } = useTranslation("$dominio")

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(details: any) => {
        if (!details.open) onClose()
      }}
    >
      <Dialog.Backdrop />
      <Dialog.Positioner>
        <Dialog.Content bg="white">
          <Dialog.Header>
            <Dialog.Title>{t("cuotas.markPaidDialog.title")}</Dialog.Title>
          </Dialog.Header>
          <Dialog.Body>
            <Text>
              {t("cuotas.markPaidDialog.questionPrefix")}{" "}
              <strong>
                {cuota?.propietario_nombre ?? "este propietario"} (
                {cuota?.anio}/{cuota?.mes})
              </strong>
              {t("cuotas.markPaidDialog.questionSuffix")}
            </Text>
          </Dialog.Body>
          <Dialog.Footer justifyContent="flex-end" gap={2} bg="white">
            <Button variant="ghost" onClick={onClose}>
              {t("cuotas.markPaidDialog.cancelButton")}
            </Button>
            <Button colorPalette="green" onClick={onConfirm} loading={loading}>
              {t("cuotas.markPaidDialog.confirmButton")}
            </Button>
          </Dialog.Footer>
        </Dialog.Content>
      </Dialog.Positioner>
    </Dialog.Root>
  )
}

// ===== Tipos de formulario =====
type LineaForm = {
  concepto: string
  descripcion: string
  importe: number | ""
}

type CuotaForm = {
  direccion_id: string
  cliente_id: string
  anio: string
  mes: string
  fecha_vencimiento: string
  notas: string
  estado_pago: EstadoCuota
  tipo_pago: TipoPagoCuota
  lineas: LineaForm[]
}

const today = new Date()
const DEFAULT_FORM: CuotaForm = {
  direccion_id: "",
  cliente_id: "",
  anio: String(today.getFullYear()),
  mes: String(today.getMonth() + 1),
  fecha_vencimiento: "",
  notas: "",
  estado_pago: EstadoCuota.PENDIENTE,
  tipo_pago: TipoPagoCuota.SIN_DEFINIR,
  lineas: [
    {
      concepto: "Cuota comunidad",
      descripcion: "",
      importe: "",
    },
  ],
}

function CuotasPage() {
  const { t } = useTranslation("$dominio")
  const toast = useCustomToast()
  const qc = useQueryClient()

  const [filtersOpen, setFiltersOpen] = useState(true)
  const [draft, setDraft] = useState<FiltersDraft>(DEFAULT_FILTERS)
  const [applied, setApplied] = useState<FiltersDraft>(DEFAULT_FILTERS)

  const [form, setForm] = useState<CuotaForm>(DEFAULT_FORM)

  const [isFormOpen, setIsFormOpen] = useState(false)
  const [detalleOpen, setDetalleOpen] = useState(false)
  const [detalleCuota, setDetalleCuota] = useState<CuotaRead | null>(null)

  const [cuotaToMarkPaid, setCuotaToMarkPaid] = useState<CuotaRead | null>(null)
  const [markPaidDialogOpen, setMarkPaidDialogOpen] = useState(false)

  const { data: direcciones, isLoading: loadingDirecciones } = useQuery({
    queryKey: ["direcciones"],
    queryFn: () => DireccionClienteService.direccionClienteListarDirecciones(),
  })

  const { data: clientes, isLoading: loadingClientes } = useQuery({
    queryKey: ["clientes"],
    queryFn: () => ClientesService.clientesListarClientes(),
  })

  const { data: cuotas, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ["cuotas", applied],
    queryFn: () =>
      CuotasService.cuotasBuscarCuotas(
        applied.direccion_id || undefined,
        undefined, // cliente_id (de momento filtro por q + direccion)
        applied.anio ? Number(applied.anio) : undefined,
        applied.mes ? Number(applied.mes) : undefined,
        (applied.estado_pago || undefined) as EstadoCuota | undefined,
        applied.q || undefined
      ),
  })

  const direccionById = useMemo(() => {
    const map = new Map<string, DireccionClienteRead>()
    ;(direcciones ?? []).forEach((d: DireccionClienteRead) => {
      map.set(String(d.id), d)
    })
    return map
  }, [direcciones])

  const clienteById = useMemo(() => {
    const map = new Map<string, ClienteOut>()
    ;(clientes ?? []).forEach((c: ClienteOut) => {
      map.set(String(c.id), c)
    })
    return map
  }, [clientes])

  const direccionesOptions: Opt[] = useMemo(() => {
    return (direcciones ?? []).map((d: DireccionClienteRead) => {
      const direccionLabel = formatDireccion(d)
      const cli = clienteById.get(String(d.cliente_id))
      const nombreCli = cli ? `${cli.nombre ?? ""} ${cli.apellido_1 ?? ""}`.trim() : ""
      const emailCli = cli?.email ?? ""
      const searchableText = [direccionLabel, nombreCli, emailCli].filter(Boolean).join(" ")
      return {
        id: String(d.id),
        descripcion: direccionLabel,
        searchableText,
      }
    })
  }, [direcciones, clienteById])

  const estadosOptions: Opt[] = useMemo(
    () => [
      { id: "", descripcion: t("cuotas.filters.allStates") },
      ...Object.values(EstadoCuota).map((est) => ({
        id: String(est),
        descripcion: capitalize(String(est)),
      })),
    ],
    [t]
  )

  const direccionSeleccionada = useMemo(() => {
    if (!form.direccion_id) return null
    return direccionById.get(String(form.direccion_id)) ?? null
  }, [form.direccion_id, direccionById])

  const propietarioSeleccionado = useMemo(() => {
    if (!direccionSeleccionada) return null
    const cli = clienteById.get(String(direccionSeleccionada.cliente_id))
    return cli ?? null
  }, [direccionSeleccionada, clienteById])

  const onChangeForm = (field: keyof CuotaForm, value: any) => {
    setForm((f) => ({ ...f, [field]: value }))
  }

  const onChangeLinea = (idx: number, field: keyof LineaForm, value: any) => {
    setForm((f) => {
      const next = [...f.lineas]
      const target = { ...next[idx], [field]: value }
      next[idx] = target
      return { ...f, lineas: next }
    })
  }

  const addLinea = () => {
    setForm((f) => ({
      ...f,
      lineas: [
        ...f.lineas,
        { concepto: "", descripcion: "", importe: "" },
      ],
    }))
  }

  const removeLinea = (idx: number) => {
    setForm((f) => ({
      ...f,
      lineas: f.lineas.filter((_, i) => i !== idx),
    }))
  }

  const resetForm = () => setForm(DEFAULT_FORM)

  const crearMutation = useMutation({
    mutationFn: async () => {
      if (!form.direccion_id) {
        throw new Error(t("cuotas.validation.missingAddress"))
      }
      if (!form.cliente_id) {
        throw new Error(t("cuotas.validation.missingOwner"))
      }
      const anioNum = Number(form.anio)
      const mesNum = Number(form.mes)
      if (!anioNum || !mesNum) {
        throw new Error(t("cuotas.validation.missingPeriod"))
      }

      const lineasPayload = form.lineas
        .filter((l) => (l.concepto ?? "").trim() !== "")
        .map((l, idx) => ({
          concepto: l.concepto.trim(),
          descripcion: l.descripcion?.trim() || undefined,
          importe: typeof l.importe === "string" ? Number(l.importe || 0) : l.importe || 0,
          orden: idx,
        }))

      if (!lineasPayload.length) {
        throw new Error(t("cuotas.validation.missingLines"))
      }

      const payload = {
        direccion_id: form.direccion_id,
        cliente_id: form.cliente_id,
        anio: anioNum,
        mes: mesNum,
        fecha_vencimiento: form.fecha_vencimiento || undefined,
        estado_pago: form.estado_pago,
        tipo_pago: form.tipo_pago,
        notas: form.notas?.trim() || undefined,
        lineas: lineasPayload,
      }

      return CuotasService.cuotasCrearCuota(payload as any)
    },
    onSuccess: () => {
      toast.showSuccessToast(t("cuotas.toasts.createSuccess"))
      qc.invalidateQueries({ queryKey: ["cuotas"] })
      resetForm()
      setIsFormOpen(false)
    },
    onError: (err: any) => {
      const fallback = t("cuotas.toasts.createErrorDefault")
      const msg = err?.body?.detail ?? err?.message ?? fallback
      toast.showErrorToast(String(msg))
    },
  })

  const marcarPagadaMutation = useMutation({
    mutationFn: (id: string) =>
      CuotasService.cuotasActualizarCuota(id, {
        estado_pago: EstadoCuota.PAGADA,
        fecha_pago: new Date().toISOString().slice(0, 10),
      } as any),
    onSuccess: () => {
      toast.showSuccessToast(t("cuotas.toasts.markPaidSuccess"))
      qc.invalidateQueries({ queryKey: ["cuotas"] })
    },
    onError: () => toast.showErrorToast(t("cuotas.toasts.markPaidError")),
    onSettled: () => {
      setMarkPaidDialogOpen(false)
      setCuotaToMarkPaid(null)
    },
  })

  const applyFilters = () => setApplied(draft)
  const resetFilters = () => {
    setDraft(DEFAULT_FILTERS)
    setApplied(DEFAULT_FILTERS)
  }

  const formatDate = (s?: string | null) =>
    s ? new Date(s).toLocaleDateString() : "—"

  const formatDateTime = (s?: string | null) =>
    s ? new Date(s).toLocaleString() : "—"

  const totalFormImporte = useMemo(
    () =>
      form.lineas.reduce((acc, l) => {
        const val =
          typeof l.importe === "string"
            ? Number(l.importe || 0)
            : (l.importe as number) || 0
        return acc + (isNaN(val) ? 0 : val)
      }, 0),
    [form.lineas]
  )

  return (
    <Container maxW="full" pb={6}>
      <HStack justify="space-between" mb={2}>
        <Heading size="lg">{t("cuotas.title")}</Heading>
        <Button
          size="sm"
          variant="ghost"
          onClick={() => setFiltersOpen((v) => !v)}
        >
          <HStack gap={2}>
            <Icon as={filtersOpen ? FiEyeOff : FiEye} />
            <span>
              {filtersOpen
                ? t("cuotas.filters.hide")
                : t("cuotas.filters.show")}
            </span>
          </HStack>
        </Button>
      </HStack>

      <Text mb={4}>{t("cuotas.description")}</Text>

      {/* Barra de filtros */}
      <Box mb={4} borderWidth="1px" borderRadius="lg" p={3} bg="white">
        <CuotasFilterBar
          value={draft}
          onChange={setDraft}
          onSubmit={applyFilters}
          onReset={resetFilters}
          isOpen={filtersOpen}
          direccionesOptions={[
            { id: "", descripcion: t("cuotas.filters.allAddresses") },
            ...direccionesOptions,
          ]}
          estadosOptions={estadosOptions}
        />
      </Box>

      {/* Acciones secundarias */}
      <HStack gap={2} mb={3} wrap="wrap">
        <Button
          size="sm"
          colorPalette="blue"
          onClick={() => {
            resetForm()
            setIsFormOpen(true)
          }}
        >
          <HStack gap={2}>
            <Icon as={FiFilePlus} />
            <span>{t("cuotas.actions.newQuota")}</span>
          </HStack>
        </Button>
        <Button onClick={() => refetch()} loading={isFetching} size="sm">
          <HStack gap={2}>
            <Icon as={FiRefreshCcw} />
            <span>{t("cuotas.actions.refresh")}</span>
          </HStack>
        </Button>
      </HStack>

      {/* Listado de cuotas */}
      {isLoading ? (
        <Flex justify="center" py={10}>
          <Spinner size="lg" />
        </Flex>
      ) : error ? (
        <Box borderWidth="1px" p={4} borderRadius="lg" bg="red.50">
          {t("cuotas.error.loading")}
        </Box>
      ) : (
        <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden">
          <Table.Root size="sm">
            <Table.Header>
              <Table.Row>
                <Table.ColumnHeader>
                  {t("cuotas.table.headers.address")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("cuotas.table.headers.owner")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("cuotas.table.headers.period")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("cuotas.table.headers.totalAmount")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("cuotas.table.headers.status")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("cuotas.table.headers.paymentType")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("cuotas.table.headers.actions")}
                </Table.ColumnHeader>
              </Table.Row>
            </Table.Header>
            <Table.Body>
              {(cuotas ?? []).map((c: CuotaRead) => {
                const estado = String(c.estado_pago || "")
                const estadoLower = estado.toLowerCase()
                const estadoColor =
                  cuotaEstadoColors[estadoLower] ?? "gray.100"
                const isPagada = estadoLower === "pagada"

                return (
                  <Table.Row key={c.id} _hover={{ bg: "gray.50" }}>
                    <Table.Cell>{c.direccion_label || "—"}</Table.Cell>
                    <Table.Cell>
                      <Text fontWeight="medium">
                        {c.propietario_nombre || "—"}
                      </Text>
                      <Text fontSize="xs" color="gray.600">
                        {c.propietario_email || "—"}{" "}
                        {c.propietario_telefono
                          ? `· ${c.propietario_telefono}`
                          : ""}
                      </Text>
                    </Table.Cell>
                    <Table.Cell>
                      {c.mes}/{c.anio}
                    </Table.Cell>
                    <Table.Cell>{formatMoney(c.importe_total)}</Table.Cell>
                    <Table.Cell>
                      <Box
                        px={2}
                        py={1}
                        bg={estadoColor}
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
                        {capitalize(estado)}
                      </Box>
                    </Table.Cell>
                    <Table.Cell>{capitalize(String(c.tipo_pago || ""))}</Table.Cell>
                    <Table.Cell>
                      <HStack>
                        {/* Ver */}
                        <Button
                          size="xs"
                          variant="ghost"
                          borderWidth="1px"
                          borderColor="gray.200"
                          _hover={{ borderColor: "gray.300", bg: "gray.50" }}
                          onClick={() => {
                            setDetalleCuota(c)
                            setDetalleOpen(true)
                          }}
                        >
                          <HStack gap={1}>
                            <Icon as={FiEye} />
                            <span>{t("cuotas.table.actions.view")}</span>
                          </HStack>
                        </Button>

                        {/* Marcar pagada */}
                        <Button
                          size="xs"
                          variant="ghost"
                          colorPalette="green"
                          borderWidth="1px"
                          borderColor="gray.200"
                          _hover={{
                            borderColor: "gray.300",
                            bg: "green.50",
                          }}
                          disabled={isPagada}
                          onClick={() => {
                            setCuotaToMarkPaid(c)
                            setMarkPaidDialogOpen(true)
                          }}
                        >
                          <HStack gap={1}>
                            <Icon as={FiCheckCircle} />
                            <span>
                              {isPagada
                                ? t("cuotas.table.actions.paid")
                                : t("cuotas.table.actions.markPaid")}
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
          {(cuotas ?? []).length === 0 && (
            <Box p={4}>
              <Text color="gray.600">{t("cuotas.table.noData")}</Text>
            </Box>
          )}
        </Box>
      )}

      {/* Modal nueva cuota */}
      <Dialog.Root
        open={isFormOpen}
        onOpenChange={(details: any) => {
          const open = details.open
          setIsFormOpen(open)
          if (!open) {
            resetForm()
          }
        }}
        size="lg"
        scrollBehavior="inside"
      >
        <Dialog.Backdrop />
        <Dialog.Positioner>
          <Dialog.Content
            maxH="80vh"
            display="flex"
            flexDirection="column"
            my={8}
            bg="white"
          >
            <Dialog.CloseTrigger />
            <Box
              as="form"
              onSubmit={(e: React.FormEvent) => {
                e.preventDefault()
                crearMutation.mutate()
              }}
              display="flex"
              flexDirection="column"
              h="100%"
            >
              <Dialog.Header>
                <Dialog.Title>{t("cuotas.form.title")}</Dialog.Title>
              </Dialog.Header>

              <Dialog.Body maxH="70vh" overflowY="auto">
                <VStack align="stretch" gap={3}>
                  {/* Dirección */}
                  <Box>
                    <Text mb={1} fontWeight="medium">
                      {t("cuotas.form.addressLabel")}
                    </Text>
                    {loadingDirecciones || loadingClientes ? (
                      <Spinner size="sm" />
                    ) : (
                      <SearchableSelect
                        placeholder={t(
                          "cuotas.form.selectAddressPlaceholder"
                        )}
                        options={direccionesOptions}
                        value={form.direccion_id ?? ""}
                        onChange={(id) => {
                          onChangeForm("direccion_id", id)
                          const d = id ? direccionById.get(id) : undefined
                          if (d) {
                            onChangeForm("cliente_id", String(d.cliente_id))
                          } else {
                            onChangeForm("cliente_id", "")
                          }
                        }}
                        minW="100%"
                      />
                    )}

                    {direccionSeleccionada && (
                      <Box mt={2} fontSize="sm" color="gray.600">
                        <Text>
                          <strong>{t("cuotas.form.ownerLabel")} </strong>
                          {propietarioSeleccionado
                            ? `${(propietarioSeleccionado.nombre ?? "").trim()} ${(propietarioSeleccionado.apellido_1 ?? "").trim()}`.trim() ||
                              propietarioSeleccionado.nombre
                            : "—"}
                        </Text>
                        <Text>
                          <strong>{t("cuotas.form.ownerContactLabel")} </strong>
                          {propietarioSeleccionado?.email || "—"}{" "}
                          {propietarioSeleccionado?.telefono
                            ? `· ${propietarioSeleccionado.telefono}`
                            : ""}
                        </Text>
                      </Box>
                    )}
                  </Box>

                  {/* Periodo */}
                  <HStack>
                    <Box flex="1">
                      <Text mb={1} fontWeight="medium">
                        {t("cuotas.form.yearLabel")}
                      </Text>
                      <Input
                        type="number"
                        value={form.anio}
                        onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                          onChangeForm("anio", e.target.value)
                        }
                      />
                    </Box>
                    <Box flex="1">
                      <Text mb={1} fontWeight="medium">
                        {t("cuotas.form.monthLabel")}
                      </Text>
                      <Input
                        type="number"
                        min={1}
                        max={12}
                        value={form.mes}
                        onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                          onChangeForm("mes", e.target.value)
                        }
                      />
                    </Box>
                  </HStack>

                  {/* Fecha vencimiento */}
                  <Box>
                    <Text mb={1} fontWeight="medium">
                      {t("cuotas.form.dueDateLabel")}
                    </Text>
                    <Input
                      type="date"
                      value={form.fecha_vencimiento}
                      onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                        onChangeForm("fecha_vencimiento", e.target.value)
                      }
                    />
                  </Box>

                  {/* Estado + tipo pago */}
                  <HStack>
                    <Box flex="1">
                      <Text mb={1} fontWeight="medium">
                        {t("cuotas.form.paymentStatusLabel")}
                      </Text>
                      <SearchableSelect
                        placeholder={t("cuotas.form.selectStatusPlaceholder")}
                        options={Object.values(EstadoCuota).map((est) => ({
                          id: String(est),
                          descripcion: capitalize(String(est)),
                        }))}
                        value={form.estado_pago}
                        onChange={(id) =>
                          onChangeForm("estado_pago", id as EstadoCuota)
                        }
                        minW="100%"
                      />
                    </Box>
                    <Box flex="1">
                      <Text mb={1} fontWeight="medium">
                        {t("cuotas.form.paymentTypeLabel")}
                      </Text>
                      <SearchableSelect
                        placeholder={t(
                          "cuotas.form.selectPaymentTypePlaceholder"
                        )}
                        options={Object.values(TipoPagoCuota).map((tp) => ({
                          id: String(tp),
                          descripcion: capitalize(String(tp).replace("_", " ")),
                        }))}
                        value={form.tipo_pago}
                        onChange={(id) =>
                          onChangeForm("tipo_pago", id as TipoPagoCuota)
                        }
                        minW="100%"
                      />
                    </Box>
                  </HStack>

                  {/* Notas */}
                  <Box>
                    <Text mb={1} fontWeight="medium">
                      {t("cuotas.form.notesLabel")}
                    </Text>
                    <Input
                      value={form.notas}
                      onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                        onChangeForm("notas", e.target.value)
                      }
                    />
                  </Box>

                  {/* Líneas / conceptos */}
                  <Box>
                    <HStack justify="space-between" mb={2}>
                      <Text fontWeight="medium">
                        {t("cuotas.form.linesTitle")}
                      </Text>
                      <Button
                        size="xs"
                        variant="outline"
                        onClick={addLinea}
                      >
                        {t("cuotas.form.addLineButton")}
                      </Button>
                    </HStack>

                    {form.lineas.length === 0 ? (
                      <Text fontSize="sm" color="gray.500">
                        {t("cuotas.form.noLines")}
                      </Text>
                    ) : (
                      <VStack align="stretch" gap={2}>
                        {form.lineas.map((l, idx) => (
                          <Box
                            key={idx}
                            borderWidth="1px"
                            borderRadius="md"
                            p={2}
                            bg="gray.50"
                          >
                            <HStack align="flex-start" gap={2}>
                              <Box flex="2">
                                <Text mb={1} fontSize="sm">
                                  {t("cuotas.form.line.conceptLabel")}
                                </Text>
                                <Input
                                  value={l.concepto}
                                  onChange={(
                                    e: React.ChangeEvent<HTMLInputElement>
                                  ) =>
                                    onChangeLinea(
                                      idx,
                                      "concepto",
                                      e.target.value
                                    )
                                  }
                                />
                              </Box>
                              <Box flex="3">
                                <Text mb={1} fontSize="sm">
                                  {t("cuotas.form.line.descriptionLabel")}
                                </Text>
                                <Input
                                  value={l.descripcion}
                                  onChange={(
                                    e: React.ChangeEvent<HTMLInputElement>
                                  ) =>
                                    onChangeLinea(
                                      idx,
                                      "descripcion",
                                      e.target.value
                                    )
                                  }
                                />
                              </Box>
                              <Box flex="1">
                                <Text mb={1} fontSize="sm">
                                  {t("cuotas.form.line.amountLabel")}
                                </Text>
                                <Input
                                  type="number"
                                  step="0.01"
                                  value={l.importe}
                                  onChange={(
                                    e: React.ChangeEvent<HTMLInputElement>
                                  ) =>
                                    onChangeLinea(
                                      idx,
                                      "importe",
                                      e.target.value
                                    )
                                  }
                                />
                              </Box>
                              <Box pt={6}>
                                <Button
                                  size="xs"
                                  variant="ghost"
                                  colorPalette="red"
                                  onClick={() => removeLinea(idx)}
                                >
                                  {t("cuotas.form.line.removeButton")}
                                </Button>
                              </Box>
                            </HStack>
                          </Box>
                        ))}
                      </VStack>
                    )}

                    <Box mt={3}>
                      <Text fontSize="sm" color="gray.700">
                        <strong>
                          {t("cuotas.form.totalEstimatedLabel")}
                        </strong>{" "}
                        {formatMoney(totalFormImporte)}
                      </Text>
                    </Box>
                  </Box>
                </VStack>
              </Dialog.Body>

              <Dialog.Footer justifyContent="flex-end" bg="white" gap={2}>
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => {
                    setIsFormOpen(false)
                    resetForm()
                  }}
                >
                  {t("cuotas.form.cancelButton")}
                </Button>
                <Button
                  type="submit"
                  colorPalette="blue"
                  loading={crearMutation.isPending}
                >
                  {t("cuotas.form.submitButton")}
                </Button>
              </Dialog.Footer>
            </Box>
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>

      {/* Modal de detalle */}
      <Dialog.Root
        open={detalleOpen}
        onOpenChange={(details: any) => {
          if (!details.open) {
            setDetalleOpen(false)
            setDetalleCuota(null)
          }
        }}
        size="lg"
        scrollBehavior="inside"
      >
        <Dialog.Backdrop />
        <Dialog.Positioner>
          <Dialog.Content
            bg="white"
            my={8}
            maxH="80vh"
            display="flex"
            flexDirection="column"
          >
            <Dialog.CloseTrigger />
            <Dialog.Header>
              <Dialog.Title>{t("cuotas.detail.title")}</Dialog.Title>
            </Dialog.Header>
            <Dialog.Body maxH="70vh" overflowY="auto">
              {detalleCuota ? (
                <Box
                  display="grid"
                  gridTemplateColumns={{ base: "1fr", md: "220px 1fr" }}
                  columnGap={6}
                  rowGap={2}
                >
                  <Text fontWeight="medium">
                    {t("cuotas.detail.fields.address")}
                  </Text>
                  <Text>{detalleCuota.direccion_label || "—"}</Text>

                  <Text fontWeight="medium">
                    {t("cuotas.detail.fields.owner")}
                  </Text>
                  <Box>
                    <Text>
                      {detalleCuota.propietario_nombre || "—"}
                    </Text>
                    <Text fontSize="sm" color="gray.600">
                      {detalleCuota.propietario_email || "—"}{" "}
                      {detalleCuota.propietario_telefono
                        ? `· ${detalleCuota.propietario_telefono}`
                        : ""}
                    </Text>
                  </Box>

                  <Text fontWeight="medium">
                    {t("cuotas.detail.fields.period")}
                  </Text>
                  <Text>
                    {detalleCuota.mes}/{detalleCuota.anio}
                  </Text>

                  <Text fontWeight="medium">
                    {t("cuotas.detail.fields.dueDate")}
                  </Text>
                  <Text>{formatDate(detalleCuota.fecha_vencimiento)}</Text>

                  <Text fontWeight="medium">
                    {t("cuotas.detail.fields.paymentStatus")}
                  </Text>
                  <Text>{capitalize(String(detalleCuota.estado_pago || ""))}</Text>

                  <Text fontWeight="medium">
                    {t("cuotas.detail.fields.paymentType")}
                  </Text>
                  <Text>{capitalize(String(detalleCuota.tipo_pago || ""))}</Text>

                  <Text fontWeight="medium">
                    {t("cuotas.detail.fields.paymentDate")}
                  </Text>
                  <Text>{formatDate(detalleCuota.fecha_pago)}</Text>

                  <Text fontWeight="medium">
                    {t("cuotas.detail.fields.totalAmount")}
                  </Text>
                  <Text>{formatMoney(detalleCuota.importe_total)}</Text>

                  <Text fontWeight="medium">
                    {t("cuotas.detail.fields.notes")}
                  </Text>
                  <Text>{detalleCuota.notas || "—"}</Text>

                  <Text fontWeight="medium">
                    {t("cuotas.detail.fields.createdAt")}
                  </Text>
                  <Text>{formatDateTime(detalleCuota.created_at)}</Text>

                  <Text fontWeight="medium">
                    {t("cuotas.detail.fields.updatedAt")}
                  </Text>
                  <Text>{formatDateTime(detalleCuota.updated_at)}</Text>

                  {/* Líneas */}
                  <Text fontWeight="medium">
                    {t("cuotas.detail.fields.lines")}
                  </Text>
                  <Box>
                    {detalleCuota.lineas && detalleCuota.lineas.length > 0 ? (
                      <Table.Root size="sm">
                        <Table.Header>
                          <Table.Row>
                            <Table.ColumnHeader>
                              {t("cuotas.detail.lines.headers.concept")}
                            </Table.ColumnHeader>
                            <Table.ColumnHeader>
                              {t("cuotas.detail.lines.headers.description")}
                            </Table.ColumnHeader>
                            <Table.ColumnHeader style={{ textAlign: "right" }}>
                              {t("cuotas.detail.lines.headers.amount")}
                            </Table.ColumnHeader>
                          </Table.Row>
                        </Table.Header>
                        <Table.Body>
                          {detalleCuota.lineas.map((l) => (
                            <Table.Row key={l.id}>
                              <Table.Cell>{l.concepto}</Table.Cell>
                              <Table.Cell>{l.descripcion || "—"}</Table.Cell>
                              <Table.Cell style={{ textAlign: "right" }}>
                                {formatMoney(l.importe)}
                              </Table.Cell>
                            </Table.Row>
                          ))}
                        </Table.Body>
                      </Table.Root>
                    ) : (
                      <Text color="gray.600" fontSize="sm">
                        {t("cuotas.detail.lines.empty")}
                      </Text>
                    )}
                  </Box>
                </Box>
              ) : (
                <Text color="gray.600">{t("cuotas.detail.noData")}</Text>
              )}
            </Dialog.Body>
            <Dialog.Footer justifyContent="flex-end" bg="white">
              <Button variant="ghost" onClick={() => setDetalleOpen(false)}>
                {t("cuotas.detail.closeButton")}
              </Button>
            </Dialog.Footer>
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>

      {/* Diálogo marcar pagada */}
      <MarcarPagadaDialog
        open={markPaidDialogOpen}
        cuota={cuotaToMarkPaid}
        loading={marcarPagadaMutation.isPending}
        onConfirm={() => {
          if (!cuotaToMarkPaid?.id) return
          marcarPagadaMutation.mutate(String(cuotaToMarkPaid.id))
        }}
        onClose={() => {
          if (marcarPagadaMutation.isPending) return
          setMarkPaidDialogOpen(false)
          setCuotaToMarkPaid(null)
        }}
      />
    </Container>
  )
}

export default CuotasPage
