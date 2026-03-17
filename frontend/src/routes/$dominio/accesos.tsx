import {
  type AccesoCreate,
  type AccesoRead,
  type AccesoUpdate,
  AccesosService,
  type CuentaOut,
  CuentasService,
  type DireccionRead,
  DireccionService,
  type EdificioRead,
  EdificiosService,
  EstadoAcceso,
  type UserPublic,
} from "@/client"
import { PhoneField } from "@/components/ui/PhoneField"
import {
  PaginationItems,
  PaginationNextTrigger,
  PaginationPrevTrigger,
  PaginationRoot,
} from "@/components/ui/pagination"
import useCustomToast from "@/hooks/useCustomToast"
import {
  RouteTemplate,
  getHomeRouteForRole,
  isRouteAllowedForRole,
  mapRawRole,
} from "@/security/rolePermissions"
import {
  Box,
  Button,
  Container,
  Dialog,
  Flex,
  HStack,
  Heading,
  Icon,
  Input,
  Popover,
  Spinner,
  Switch,
  Table,
  Text,
  VStack,
} from "@chakra-ui/react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createRoute, redirect, useNavigate } from "@tanstack/react-router"
// src/routes/$dominio/accesos.tsx
import React, { useMemo, useState, useEffect } from "react"
import { useTranslation } from "react-i18next"
import {
  FiCamera,
  FiChevronDown,
  FiEdit2,
  FiEye,
  FiEyeOff,
  FiFilePlus,
  FiRefreshCcw,
  FiSearch,
  FiXCircle,
} from "react-icons/fi"
import QRCode from "react-qr-code"
import { DominioLayoutRoute } from "./_layout"

export const DominioAccesosRoute = createRoute({
  path: "/accesos",
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
    const qc = context.queryClient
    const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
    const role = mapRawRole(currentUser?.role_name)
    if (!isRouteAllowedForRole(role, RouteTemplate.ACCESOS)) {
      const to = getHomeRouteForRole(role)
      throw redirect({
        to,
        params: { dominio: params.dominio },
        replace: true,
      })
    }
  },
  component: AccesosPage,
})

const PER_PAGE = 6

// ===== Helpers =====

// formato completo de dirección
function formatDireccion(d?: DireccionRead | null): string {
  if (!d) return "—"
  const calleNum = [
    d.calle,
    d.numero_calle != null && d.numero_calle !== 0
      ? String(d.numero_calle)
      : "",
  ]
    .filter(Boolean)
    .join(" ")

  const parts = [
    calleNum,
    d.nombre_edificio,
    d.unidad,
    d.referencia,
    d.sector,
    d.poblacion,
    d.provincia,
    d.codigo_postal,
  ]
    .map((x) => (x ?? "").toString().trim())
    .filter(Boolean)

  return parts.length
    ? parts.join(", ")
    : String(d.etiqueta ?? "").trim() || "—"
}

const isValidEmail = (email: string): boolean => {
  const trimmed = email.trim()
  if (!trimmed) return false
  // Validación básica de email
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)
}

// nombre + apellido_1 de la cuenta
const formatCuentaNombre = (cuenta?: CuentaOut | null): string => {
  if (!cuenta) return ""
  const nombre = (cuenta.nombre ?? "").trim()
  const apellido1 = (cuenta.apellido_1 ?? "").trim()
  const full = [nombre, apellido1].filter(Boolean).join(" ")
  return full || nombre || apellido1 || ""
}

// ====== SearchableSelect genérico (mismo look&feel que órdenes) ======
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

  const finalPlaceholder =
    placeholder ?? t("accesos.searchableSelect.placeholder")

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
                  placeholder={t("accesos.searchableSelect.searchPlaceholder")}
                  value={query}
                  onChange={(e) => setQuery(e.currentTarget.value)}
                />
              </HStack>

              <Box maxH="240px" overflowY="auto" pr={1}>
                {filtered.length === 0 ? (
                  <Text color="gray.500" fontSize="sm">
                    {t("accesos.searchableSelect.empty")}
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
                  {t("accesos.searchableSelect.clear")}
                </Button>
                <Popover.CloseTrigger asChild>
                  <Button size="xs" variant="subtle">
                    {t("accesos.searchableSelect.done")}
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

// ====== Filtros accesos (draft/applied) ======
type FiltersDraft = {
  q: string
  estado: string
  edificio_id: string
  desde: string
  hasta: string
}

const DEFAULT_FILTERS: FiltersDraft = {
  q: "",
  estado: "",
  edificio_id: "",
  desde: "",
  hasta: "",
}

/* ===== Barra de filtros (inputs arriba, botones abajo) ===== */
const AccesosFilterBar = React.memo(function AccesosFilterBar({
  value,
  onChange,
  onSubmit,
  onReset,
  isOpen,
  edificiosOptions,
  estadosOptions,
}: {
  value: FiltersDraft
  onChange: (f: FiltersDraft) => void
  onSubmit: () => void
  onReset: () => void
  isOpen: boolean
  edificiosOptions: Opt[]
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
          md: "300px 180px 180px 200px 200px",
        }}
        gap={3}
        alignItems="end"
      >
        {/* Buscar */}
        <Box maxW="300px" w="100%" overflow="hidden">
          <Text mb={1} color="gray.600" fontSize="sm">
            {t("accesos.filters.search.label")}
          </Text>
          <Input
            placeholder={t("accesos.filters.search.placeholder")}
            value={v.q}
            onChange={(e) => onChange({ ...v, q: e.currentTarget.value })}
            size="sm"
            borderColor="gray.300"
            autoComplete="off"
          />
        </Box>

        {/* Desde */}
        <Box maxW="180px" w="100%">
          <Text mb={1} color="gray.600" fontSize="sm">
            {t("accesos.filters.from")}
          </Text>
          <Input
            type="datetime-local"
            value={v.desde}
            onChange={(e) => onChange({ ...v, desde: e.currentTarget.value })}
            size="sm"
            borderColor="gray.300"
          />
        </Box>

        {/* Hasta */}
        <Box maxW="180px" w="100%">
          <Text mb={1} color="gray.600" fontSize="sm">
            {t("accesos.filters.to")}
          </Text>
          <Input
            type="datetime-local"
            value={v.hasta}
            onChange={(e) => onChange({ ...v, hasta: e.currentTarget.value })}
            size="sm"
            borderColor="gray.300"
          />
        </Box>

        {/* Edificio */}
        <Box maxW="200px" w="100%" overflow="hidden">
          <SearchableSelect
            label={t("accesos.filters.building")}
            options={edificiosOptions}
            value={v.edificio_id}
            onChange={(id) => onChange({ ...v, edificio_id: id })}
            minW="200px"
          />
        </Box>

        {/* Estado */}
        <Box maxW="200px" w="100%" overflow="hidden">
          <SearchableSelect
            label={t("accesos.filters.status")}
            options={estadosOptions}
            value={v.estado}
            onChange={(id) => onChange({ ...v, estado: id })}
            minW="200px"
          />
        </Box>
      </Box>

      {/* Botones debajo */}
      <HStack mt={3} gap={2} justify="flex-end">
        <Button size="sm" variant="solid" onClick={onSubmit}>
          <HStack gap={2}>
            <Icon as={FiSearch} />
            <span>{t("accesos.filters.searchButton")}</span>
          </HStack>
        </Button>
        <Button size="sm" variant="ghost" onClick={onReset}>
          <HStack gap={2}>
            <Icon as={FiXCircle} />
            <span>{t("accesos.filters.clearButton")}</span>
          </HStack>
        </Button>
      </HStack>
    </Box>
  )
})

// Colores para estado de acceso
const accesoEstadoColors: Record<string, string> = {
  pendiente: "#fef3c7",
  activo: "#d1fae5",
  consumido: "#e0e7ff",
  expirado: "#fee2e2",
  cancelado: "#fe5353ff",
}

const CANCELABLE_ESTADOS = new Set(["pendiente", "activo"])

const capitalize = (s?: string) =>
  s ? s.charAt(0).toUpperCase() + s.slice(1) : ""

// ===== Confirmación de cancelar acceso =====
function CancelAccesoDialog({
  open,
  acceso,
  onConfirm,
  onClose,
  loading,
}: {
  open: boolean
  acceso: AccesoRead | null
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
            <Dialog.Title>{t("accesos.cancelDialog.title")}</Dialog.Title>
          </Dialog.Header>
          <Dialog.Body>
            <Text>
              {t("accesos.cancelDialog.questionPrefix")}{" "}
              <strong>
                {acceso?.nombre_completo ??
                  t("accesos.cancelDialog.fallbackName")}
              </strong>
              {t("accesos.cancelDialog.questionSuffix")}
            </Text>
          </Dialog.Body>
          <Dialog.Footer justifyContent="flex-end" gap={2} bg="white">
            <Button variant="ghost" onClick={onClose}>
              {t("accesos.cancelDialog.keepButton")}
            </Button>
            <Button colorPalette="red" onClick={onConfirm} loading={loading}>
              {t("accesos.cancelDialog.confirmButton")}
            </Button>
          </Dialog.Footer>
        </Dialog.Content>
      </Dialog.Positioner>
    </Dialog.Root>
  )
}

// ===== Form por defecto =====
const DEFAULT_FORM: AccesoCreate = {
  edificio_id: "",
  direccion_id: "",
  nombre_completo: "",
  email: "",
  telefono: "",
  numero_documento: "",
  enviar_autorizado: false,
  matricula_vehiculo: "",
  num_acompanantes: 0,
  fecha_hora_entrada: "",
  fecha_hora_salida: "",
  margen_entrada: 0,
  margen_salida: 0,
}

const toDatetimeLocalInput = (value?: string | null): string => {
  if (!value) return ""
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ""
  const offsetMinutes = date.getTimezoneOffset()
  return new Date(date.getTime() - offsetMinutes * 60_000)
    .toISOString()
    .slice(0, 16)
}

function AccesosPage() {
  const { t } = useTranslation("$dominio")
  const { dominio } = DominioAccesosRoute.useParams()
  const navigate = useNavigate({ from: DominioAccesosRoute.fullPath })
  const toast = useCustomToast()
  const qc = useQueryClient()

  const [filtersOpen, setFiltersOpen] = useState(true)
  const [draft, setDraft] = useState<FiltersDraft>(DEFAULT_FILTERS)
  const [applied, setApplied] = useState<FiltersDraft>(DEFAULT_FILTERS)

  const [form, setForm] = useState<AccesoCreate>(DEFAULT_FORM)
  const [editingAccesoId, setEditingAccesoId] = useState<string | null>(null)
  const [editEstado, setEditEstado] = useState<EstadoAcceso | "">("")

  const [ultimoAcceso, setUltimoAcceso] = useState<AccesoRead | null>(null)
  const [isFormOpen, setIsFormOpen] = useState(false)

  const [accesoToCancel, setAccesoToCancel] = useState<AccesoRead | null>(null)
  const [cancelDialogOpen, setCancelDialogOpen] = useState(false)

  // modal de detalles
  const [detallesOpen, setDetallesOpen] = useState(false)
  const [detalleAcceso, setDetalleAcceso] = useState<AccesoRead | null>(null)
  const isEditMode = Boolean(editingAccesoId)

  const { data: edificios, isLoading: loadingEdificios } = useQuery({
    queryKey: ["edificios"],
    queryFn: () => EdificiosService.edificiosListarEdificios(),
  })

  const { data: direcciones, isLoading: loadingDirecciones } = useQuery({
    queryKey: ["direcciones"],
    queryFn: () => DireccionService.direccionListarDirecciones(),
  })

  const { data: cuentas } = useQuery({
    queryKey: ["cuentas"],
    queryFn: () => CuentasService.cuentasListarCuentas(),
  })

  const {
    data: accesos,
    isLoading,
    error,
    refetch,
    isFetching,
  } = useQuery({
    queryKey: ["accesos", applied],
    queryFn: () =>
      AccesosService.accesosBuscarAccesos(
        applied.desde || undefined,
        applied.hasta || undefined,
        applied.edificio_id || undefined,
        (applied.estado || undefined) as EstadoAcceso | undefined,
        applied.q || undefined,
      ),
  })

  const edificiosOptions: Opt[] = useMemo(
    () => [
      { id: "", descripcion: t("accesos.filters.allBuildings") },
      ...((edificios ?? []) as EdificioRead[]).map((e) => ({
        id: String(e.id),
        descripcion: e.nombre || String(e.id),
      })),
    ],
    [edificios, t],
  )

  const edificiosFormOptions: Opt[] = useMemo(
    () =>
      ((edificios ?? []) as EdificioRead[]).map((e) => ({
        id: String(e.id),
        descripcion: e.nombre || String(e.id),
      })),
    [edificios],
  )

  const estadosOptions: Opt[] = useMemo(
    () => [
      { id: "", descripcion: t("accesos.filters.allStates") },
      ...Object.values(EstadoAcceso).map((est) => ({
        id: String(est),
        descripcion: String(est),
      })),
    ],
    [t],
  )

  const estadosEditOptions: Opt[] = useMemo(
    () =>
      Object.values(EstadoAcceso).map((est) => ({
        id: String(est),
        descripcion: capitalize(String(est)),
      })),
    [],
  )

  const direccionById = useMemo(() => {
    const map = new Map<string, DireccionRead>()
    ;(direcciones ?? []).forEach((d: DireccionRead) => {
      map.set(String(d.id), d)
    })
    return map
  }, [direcciones])

  const cuentaById = useMemo(() => {
    const map = new Map<string, CuentaOut>()
    ;(cuentas ?? []).forEach((c: CuentaOut) => {
      map.set(String(c.id), c)
    })
    return map
  }, [cuentas])

  const direccionesOptions: Opt[] = useMemo(() => {
    return (direcciones ?? []).map((d: DireccionRead) => {
      const direccionLabel = formatDireccion(d)
      const cuenta = cuentaById.get(String((d as any).cuenta_id))
      const cuentaNombre = formatCuentaNombre(cuenta)
      const cuentaEmail = cuenta?.email ?? ""
      const cuentaTelefono = (cuenta as any)?.telefono ?? ""
      const searchableText = [
        direccionLabel,
        cuentaNombre,
        cuentaEmail,
        cuentaTelefono,
      ]
        .filter(Boolean)
        .join(" ")

      return {
        id: String(d.id),
        descripcion: direccionLabel,
        searchableText,
      }
    })
  }, [direcciones, cuentaById])

  const direccionSeleccionada = useMemo(() => {
    if (!form.direccion_id) return null
    return direccionById.get(String(form.direccion_id)) ?? null
  }, [form.direccion_id, direccionById])

  const propietarioSeleccionado = useMemo(() => {
    if (!direccionSeleccionada) return null
    const cta = cuentaById.get(String((direccionSeleccionada as any).cuenta_id))
    return cta ?? null
  }, [direccionSeleccionada, cuentaById])

  const filteredAccesos: AccesoRead[] = useMemo(() => {
    if (!accesos) return []
    const q = (applied.q ?? "").trim().toLowerCase()
    if (!q) return accesos

    return accesos.filter((a: AccesoRead) => {
      const direccion = a.direccion_id
        ? direccionById.get(String(a.direccion_id))
        : undefined
      const propietario = direccion
        ? cuentaById.get(String((direccion as any).cuenta_id))
        : undefined

      const texto = [
        a.nombre_completo,
        a.email,
        a.telefono,
        a.numero_documento,
        a.matricula_vehiculo,
        formatCuentaNombre(propietario),
        propietario?.email,
        (propietario as any)?.telefono,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()

      return texto.includes(q)
    })
  }, [accesos, applied.q, direccionById, cuentaById])

  // --- Paginación (mismo look&feel que órdenes) ---
  const [page, setPage] = useState(1)

  useEffect(() => {
    // reset page when filters change
    setPage(1)
  }, [applied.q])

  const count = filteredAccesos.length
  const paginatedAccesos = useMemo(() => {
    const start = (page - 1) * PER_PAGE
    return filteredAccesos.slice(start, start + PER_PAGE)
  }, [filteredAccesos, page])

  const onChangeForm = (field: keyof AccesoCreate, value: any) => {
    setForm((f) => ({ ...f, [field]: value }))
  }

  const resetForm = () => setForm(DEFAULT_FORM)

  const crearMutation = useMutation({
    mutationFn: (payload: AccesoCreate) =>
      AccesosService.accesosCrearAcceso(payload),
    onSuccess: (data) => {
      setUltimoAcceso(data)
      toast.showSuccessToast(t("accesos.toasts.createSuccess"))
      qc.invalidateQueries({ queryKey: ["accesos"] })
      resetForm()
      setIsFormOpen(false)
    },
    onError: (err: any) =>
      toast.showErrorToast(
        t("accesos.toasts.createError", { error: err?.message ?? "" }),
      ),
  })

  const actualizarMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: AccesoUpdate }) =>
      AccesosService.accesosActualizarAcceso(id, payload),
    onSuccess: () => {
      toast.showSuccessToast(t("accesos.toasts.updateSuccess"))
      qc.invalidateQueries({ queryKey: ["accesos"] })
      resetForm()
      setEditingAccesoId(null)
      setEditEstado("")
      setIsFormOpen(false)
    },
    onError: (err: any) =>
      toast.showErrorToast(
        t("accesos.toasts.updateError", { error: err?.message ?? "" }),
      ),
  })

  // actualizar estado a "cancelado"
  const cancelarMutation = useMutation({
    mutationFn: (id: string) => AccesosService.accesosCancelarAcceso(id),
    onSuccess: () => {
      toast.showSuccessToast(t("accesos.toasts.cancelSuccess"))
      qc.invalidateQueries({ queryKey: ["accesos"] })
    },
    onError: () => toast.showErrorToast(t("accesos.toasts.cancelError")),
    onSettled: () => {
      setCancelDialogOpen(false)
      setAccesoToCancel(null)
    },
  })

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault()

    const {
      edificio_id,
      direccion_id,
      nombre_completo,
      fecha_hora_entrada,
      fecha_hora_salida,
      enviar_autorizado,
      email,
      telefono,
      numero_documento,
      matricula_vehiculo,
      num_acompanantes,
      margen_entrada,
      margen_salida,
    } = form

    const nombreCompletoTrim = (nombre_completo ?? "").trim()
    if (
      !edificio_id ||
      !direccion_id ||
      !nombreCompletoTrim ||
      !fecha_hora_entrada ||
      !fecha_hora_salida
    ) {
      toast.showErrorToast(t("accesos.validation.missingRequired"))
      return
    }

    const emailTrim = (email ?? "").trim()
    const telefonoTrim = (telefono ?? "").trim()

    if (enviar_autorizado) {
      // Obligatorio al menos uno
      if (!emailTrim && !telefonoTrim) {
        toast.showErrorToast(t("accesos.validation.missingAuthorizedContact"))
        return
      }
      // Si hay email, debe ser válido
      if (emailTrim && !isValidEmail(emailTrim)) {
        toast.showErrorToast(t("accesos.validation.invalidEmail"))
        return
      }
    } else {
      // Si NO se envía pero hay email, validamos formato igualmente
      if (emailTrim && !isValidEmail(emailTrim)) {
        toast.showErrorToast(t("accesos.validation.invalidEmail"))
        return
      }
    }

    const payloadBase = {
      edificio_id: String(edificio_id),
      direccion_id: String(direccion_id),
      nombre_completo: nombreCompletoTrim,
      email: emailTrim || undefined,
      telefono: telefonoTrim || undefined,
      numero_documento: (numero_documento ?? "").trim() || undefined,
      enviar_autorizado: Boolean(enviar_autorizado),
      matricula_vehiculo: (matricula_vehiculo ?? "").trim() || undefined,
      num_acompanantes: Number(num_acompanantes ?? 0) || 0,
      fecha_hora_entrada,
      fecha_hora_salida,
      margen_entrada: Number(margen_entrada ?? 0) || 0,
      margen_salida: Number(margen_salida ?? 0) || 0,
    }

    if (isEditMode && editingAccesoId) {
      const updatePayload: AccesoUpdate = {
        ...payloadBase,
        estado: (editEstado || undefined) as EstadoAcceso | undefined,
      }
      actualizarMutation.mutate({
        id: editingAccesoId,
        payload: updatePayload,
      })
      return
    }

    crearMutation.mutate(payloadBase)
  }

  const applyFilters = () => setApplied(draft)
  const resetFilters = () => {
    setDraft(DEFAULT_FILTERS)
    setApplied(DEFAULT_FILTERS)
  }

  const formatDateTime = (s?: string | null) =>
    s ? new Date(s).toLocaleString() : "—"

  const openCreateForm = () => {
    setEditingAccesoId(null)
    setEditEstado("")
    resetForm()
    setIsFormOpen(true)
  }

  const openEditForm = (acceso: AccesoRead) => {
    setEditingAccesoId(String(acceso.id))
    setEditEstado(
      acceso.estado === EstadoAcceso.CANCELADO
        ? EstadoAcceso.PENDIENTE
        : acceso.estado,
    )
    setForm({
      edificio_id: String(acceso.edificio_id),
      direccion_id: acceso.direccion_id ? String(acceso.direccion_id) : "",
      nombre_completo: acceso.nombre_completo ?? "",
      email: acceso.email ?? "",
      telefono: acceso.telefono ?? "",
      numero_documento: acceso.numero_documento ?? "",
      enviar_autorizado: acceso.enviar_autorizado ?? false,
      matricula_vehiculo: acceso.matricula_vehiculo ?? "",
      num_acompanantes: acceso.num_acompanantes ?? 0,
      fecha_hora_entrada: toDatetimeLocalInput(acceso.fecha_hora_entrada),
      fecha_hora_salida: toDatetimeLocalInput(acceso.fecha_hora_salida),
      margen_entrada: acceso.margen_entrada ?? 0,
      margen_salida: acceso.margen_salida ?? 0,
    })
    setIsFormOpen(true)
  }

  return (
    <Container maxW="full" pb={6}>
      <HStack justify="space-between" mb={2}>
        <Heading size="lg">{t("accesos.title")}</Heading>
        <Button
          size="sm"
          variant="ghost"
          onClick={() => setFiltersOpen((v) => !v)}
        >
          <HStack gap={2}>
            <Icon as={filtersOpen ? FiEyeOff : FiEye} />
            <span>
              {filtersOpen
                ? t("accesos.filters.hide")
                : t("accesos.filters.show")}
            </span>
          </HStack>
        </Button>
      </HStack>

      <Text mb={4}>{t("accesos.description")}</Text>

      {/* Barra de filtros */}
      <Box mb={4} borderWidth="1px" borderRadius="lg" p={3} bg="white">
        <AccesosFilterBar
          value={draft}
          onChange={setDraft}
          onSubmit={applyFilters}
          onReset={resetFilters}
          isOpen={filtersOpen}
          edificiosOptions={edificiosOptions}
          estadosOptions={estadosOptions}
        />
      </Box>

      {/* Acciones secundarias: NUEVO + REFRESCAR */}
      <HStack gap={2} mb={3} wrap="wrap">
        <Button
          size="sm"
          colorPalette="blue"
          onClick={openCreateForm}
        >
          <HStack gap={2}>
            <Icon as={FiFilePlus} />
            <span>{t("accesos.actions.newAccess")}</span>
          </HStack>
        </Button>
        <Button onClick={() => refetch()} loading={isFetching} size="sm">
          <HStack gap={2}>
            <Icon as={FiRefreshCcw} />
            <span>{t("accesos.actions.refresh")}</span>
          </HStack>
        </Button>
        <Button
          size="sm"
          variant="outline"
          onClick={() =>
            navigate({
              to: "/$dominio/accesos/lector-qr",
              params: { dominio },
            })
          }
        >
          <HStack gap={2}>
            <Icon as={FiCamera} />
            <span>{t("accesos.actions.openQrReader")}</span>
          </HStack>
        </Button>
      </HStack>

      {/* Listado de accesos */}
      {isLoading ? (
        <Flex justify="center" py={10}>
          <Spinner size="lg" />
        </Flex>
      ) : error ? (
        <Box borderWidth="1px" p={4} borderRadius="lg" bg="red.50">
          {t("accesos.error.loading")}
        </Box>
      ) : (
        <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden">
          <Table.Root size="sm">
            <Table.Header>
              <Table.Row>
                <Table.ColumnHeader>
                  {t("accesos.table.headers.name")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("accesos.table.headers.building")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("accesos.table.headers.owner")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("accesos.table.headers.entry")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("accesos.table.headers.exit")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("accesos.table.headers.companions")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("accesos.table.headers.plate")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("accesos.table.headers.status")}
                </Table.ColumnHeader>
                <Table.ColumnHeader>
                  {t("accesos.table.headers.actions")}
                </Table.ColumnHeader>
              </Table.Row>
            </Table.Header>
            <Table.Body>
              {paginatedAccesos.map((a: AccesoRead) => {
                const edificioNombre =
                  (edificios ?? []).find(
                    (e: EdificioRead) => String(e.id) === String(a.edificio_id),
                  )?.nombre ?? String(a.edificio_id)

                const estado = String(a.estado || "")
                const estadoLower = estado.toLowerCase()
                const estadoColor =
                  accesoEstadoColors[estadoLower] ?? "gray.100"

                const direccion = a.direccion_id
                  ? direccionById.get(String(a.direccion_id))
                  : undefined
                const propietario = direccion
                  ? cuentaById.get(String((direccion as any).cuenta_id))
                  : undefined

                const canCancel = CANCELABLE_ESTADOS.has(estadoLower)

                return (
                  <Table.Row key={a.id} _hover={{ bg: "gray.50" }}>
                    <Table.Cell>{a.nombre_completo}</Table.Cell>
                    <Table.Cell>{edificioNombre}</Table.Cell>
                    <Table.Cell>
                      {propietario ? (
                        <Box>
                          <Text fontSize="sm" fontWeight="medium">
                            {formatCuentaNombre(propietario)}
                          </Text>
                          <Text fontSize="xs" color="gray.600">
                            {(propietario.email || "—") +
                              ((propietario as any).telefono
                                ? ` · ${(propietario as any).telefono}`
                                : "")}
                          </Text>
                        </Box>
                      ) : (
                        "—"
                      )}
                    </Table.Cell>
                    <Table.Cell>
                      {a.fecha_hora_entrada
                        ? new Date(a.fecha_hora_entrada).toLocaleString()
                        : "—"}
                    </Table.Cell>
                    <Table.Cell>
                      {a.fecha_hora_salida
                        ? new Date(a.fecha_hora_salida).toLocaleString()
                        : "—"}
                    </Table.Cell>
                    <Table.Cell>{a.num_acompanantes ?? 0}</Table.Cell>
                    <Table.Cell>{a.matricula_vehiculo || "—"}</Table.Cell>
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
                            setDetalleAcceso(a)
                            setDetallesOpen(true)
                          }}
                        >
                          <HStack gap={1}>
                            <Icon as={FiEye} />
                            <span>{t("accesos.table.actions.view")}</span>
                          </HStack>
                        </Button>

                        {/* Editar */}
                        <Button
                          size="xs"
                          variant="ghost"
                          borderWidth="1px"
                          borderColor="gray.200"
                          _hover={{ borderColor: "gray.300", bg: "gray.50" }}
                          onClick={() => openEditForm(a)}
                        >
                          <HStack gap={1}>
                            <Icon as={FiEdit2} />
                            <span>{t("accesos.table.actions.editAccess")}</span>
                          </HStack>
                        </Button>

                        {/* Cancelar */}
                        <Button
                          size="xs"
                          variant="ghost"
                          colorPalette="red"
                          borderWidth="1px"
                          borderColor="gray.200"
                          _hover={{ borderColor: "gray.300", bg: "red.50" }}
                          disabled={!canCancel}
                          onClick={() => {
                            setAccesoToCancel(a)
                            setCancelDialogOpen(true)
                          }}
                        >
                          <HStack gap={1}>
                            <Icon as={FiXCircle} />
                            <span>
                              {t("accesos.table.actions.cancelAccess")}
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
          {filteredAccesos.length === 0 && (
            <Box p={4}>
              <Text color="gray.600">{t("accesos.table.noData")}</Text>
            </Box>
          )}

          {count > 0 && (
            <Box borderTopWidth="1px" py={2} bg="white">
              <Box
                overflowX={{ base: "auto", md: "auto", lg: "visible" }}
                whiteSpace="nowrap"
              >
                <Flex justifyContent="flex-end" minW="fit-content">
                  <PaginationRoot
                    count={count}
                    pageSize={PER_PAGE}
                    page={page}
                    onPageChange={({ page }) => setPage(page)}
                  >
                    <Flex>
                      <PaginationPrevTrigger />
                      <PaginationItems />
                      <PaginationNextTrigger />
                    </Flex>
                  </PaginationRoot>
                </Flex>
              </Box>
            </Box>
          )}
        </Box>
      )}

      {/* Último acceso creado + QR */}
      {ultimoAcceso?.qr_value && (
        <Box mt={6}>
          <Heading size="sm" mb={2}>
            {t("accesos.qr.lastAccessTitle")}
          </Heading>
          <Box
            p={4}
            borderWidth="1px"
            borderRadius="md"
            display="inline-block"
            bg="white"
          >
            <QRCode value={ultimoAcceso.qr_value} size={192} />
          </Box>
          {ultimoAcceso.qr_url_operador && (
            <Text mt={2} fontSize="sm">
              {t("accesos.qr.shareUrlLabel")}{" "}
              <a
                href={ultimoAcceso.qr_url_operador}
                target="_blank"
                rel="noreferrer"
              >
                {ultimoAcceso.qr_url_operador}
              </a>
            </Text>
          )}
        </Box>
      )}

      {/* Modal de nueva solicitud de acceso */}
      <Dialog.Root
        open={isFormOpen}
        onOpenChange={(details: any) => {
          const open = details.open
          setIsFormOpen(open)
          if (!open) {
            setEditingAccesoId(null)
            setEditEstado("")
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
              onSubmit={onSubmit}
              display="flex"
              flexDirection="column"
              h="100%"
            >
              <Dialog.Header>
                <Dialog.Title>
                  {isEditMode
                    ? t("accesos.form.editTitle")
                    : t("accesos.form.title")}
                </Dialog.Title>
              </Dialog.Header>

              <Dialog.Body maxH="70vh" overflowY="auto">
                <VStack align="stretch" gap={3}>
                  <Box>
                    <Text mb={1} fontWeight="medium">
                      {t("accesos.form.buildingLabel")}
                    </Text>
                    {loadingEdificios ? (
                      <Spinner size="sm" />
                    ) : (
                      <SearchableSelect
                        placeholder={t(
                          "accesos.form.selectBuildingPlaceholder",
                        )}
                        options={edificiosFormOptions}
                        value={form.edificio_id ?? ""}
                        onChange={(id) => onChangeForm("edificio_id", id)}
                        minW="100%"
                      />
                    )}
                  </Box>

                  <Box>
                    <Text mb={1} fontWeight="medium">
                      {t("accesos.form.addressLabel")}
                    </Text>
                    {loadingDirecciones ? (
                      <Spinner size="sm" />
                    ) : (
                      <SearchableSelect
                        placeholder={t("accesos.form.selectAddressPlaceholder")}
                        options={direccionesOptions}
                        value={form.direccion_id ?? ""}
                        onChange={(id) => onChangeForm("direccion_id", id)}
                        minW="100%"
                      />
                    )}

                    {direccionSeleccionada && (
                      <Box mt={2} fontSize="sm" color="gray.600">
                        <Text>
                          <strong>{t("accesos.form.ownerLabel")} </strong>
                          {formatCuentaNombre(propietarioSeleccionado) || "—"}
                        </Text>
                        <Text>
                          <strong>
                            {t("accesos.form.ownerContactLabel")}{" "}
                          </strong>
                          {propietarioSeleccionado
                            ? `${propietarioSeleccionado.email || "—"}${
                                (propietarioSeleccionado as any).telefono
                                  ? ` · ${(propietarioSeleccionado as any).telefono}`
                                  : ""
                              }`
                            : "—"}
                        </Text>
                        <Text mt={1} fontSize="xs" color="gray.500">
                          {t("accesos.form.ownerNotice")}
                        </Text>
                      </Box>
                    )}
                  </Box>

                  <Box>
                    <Text mb={1} fontWeight="medium">
                      {t("accesos.form.authorizedFullNameLabel")}
                    </Text>
                    <Input
                      value={form.nombre_completo}
                      onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                        onChangeForm("nombre_completo", e.target.value)
                      }
                    />
                  </Box>

                  {/* Enviar directamente al autorizado */}
                  <Box>
                    <Switch.Root
                      checked={form.enviar_autorizado ?? false}
                      onCheckedChange={(details: any) =>
                        onChangeForm(
                          "enviar_autorizado",
                          details.checked === true,
                        )
                      }
                    >
                      <Switch.HiddenInput />
                      <Switch.Control>
                        <Switch.Thumb />
                      </Switch.Control>
                      <Switch.Label>
                        {t("accesos.form.sendToAuthorizedSwitch")}
                      </Switch.Label>
                    </Switch.Root>
                  </Box>

                  {/* Email + Teléfono: bloque condicionado por enviar_autorizado */}
                  <Box position="relative">
                    {/* Overlay para bloquear interacción cuando no está activo */}
                    {!form.enviar_autorizado && (
                      <Box
                        position="absolute"
                        top={0}
                        left={0}
                        right={0}
                        bottom={0}
                        zIndex={1}
                        pointerEvents="auto"
                      />
                    )}

                    <HStack
                      opacity={form.enviar_autorizado ? 1 : 0.4}
                      align="flex-start"
                    >
                      <Box flex="1">
                        <Text mb={1} fontWeight="medium">
                          {t("accesos.form.authorizedEmailLabel")}
                          {form.enviar_autorizado
                            ? t("accesos.form.authorizedContactRequiredSuffix")
                            : ""}
                        </Text>
                        <Input
                          type="email"
                          value={form.email ?? ""}
                          onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                            onChangeForm("email", e.target.value)
                          }
                        />
                      </Box>
                      <Box flex="1">
                        <PhoneField
                          label={t("accesos.form.authorizedPhoneLabel")}
                          defaultCountry="do"
                          value={form.telefono ?? ""}
                          onChange={(val) => onChangeForm("telefono", val)}
                        />
                      </Box>
                    </HStack>
                  </Box>

                  <Box>
                    <Text mb={1} fontWeight="medium">
                      {t("accesos.form.documentNumberLabel")}
                    </Text>
                    <Input
                      value={form.numero_documento ?? ""}
                      onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                        onChangeForm("numero_documento", e.target.value)
                      }
                    />
                  </Box>

                  <HStack>
                    <Box flex="1">
                      <Text mb={1} fontWeight="medium">
                        {t("accesos.form.entryDateTimeLabel")}
                      </Text>
                      <Input
                        type="datetime-local"
                        value={form.fecha_hora_entrada}
                        onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                          onChangeForm("fecha_hora_entrada", e.target.value)
                        }
                      />
                    </Box>
                    <Box flex="1">
                      <Text mb={1} fontWeight="medium">
                        {t("accesos.form.exitDateTimeLabel")}
                      </Text>
                      <Input
                        type="datetime-local"
                        value={form.fecha_hora_salida}
                        onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                          onChangeForm("fecha_hora_salida", e.target.value)
                        }
                      />
                    </Box>
                  </HStack>

                  {isEditMode && (
                    <Box>
                      <Text mb={1} fontWeight="medium">
                        {t("accesos.filters.status")}
                      </Text>
                      <SearchableSelect
                        options={estadosEditOptions}
                        value={editEstado}
                        onChange={(id) => setEditEstado(id as EstadoAcceso)}
                        minW="100%"
                      />
                    </Box>
                  )}

                  <HStack>
                    <Box flex="1">
                      <Text mb={1} fontWeight="medium">
                        {t("accesos.form.entryMarginLabel")}
                      </Text>
                      <Input
                        type="number"
                        value={form.margen_entrada ?? 0}
                        onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                          onChangeForm(
                            "margen_entrada",
                            Number(e.target.value) || 0,
                          )
                        }
                      />
                    </Box>
                    <Box flex="1">
                      <Text mb={1} fontWeight="medium">
                        {t("accesos.form.exitMarginLabel")}
                      </Text>
                      <Input
                        type="number"
                        value={form.margen_salida ?? 0}
                        onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                          onChangeForm(
                            "margen_salida",
                            Number(e.target.value) || 0,
                          )
                        }
                      />
                    </Box>
                  </HStack>

                  <HStack>
                    <Box flex="1">
                      <Text mb={1} fontWeight="medium">
                        {t("accesos.form.companionsLabel")}
                      </Text>
                      <Input
                        type="number"
                        value={form.num_acompanantes ?? 0}
                        onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                          onChangeForm(
                            "num_acompanantes",
                            Number(e.target.value) || 0,
                          )
                        }
                      />
                    </Box>
                    <Box flex="1">
                      <Text mb={1} fontWeight="medium">
                        {t("accesos.form.vehiclePlateLabel")}
                      </Text>
                      <Input
                        value={form.matricula_vehiculo ?? ""}
                        onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                          onChangeForm("matricula_vehiculo", e.target.value)
                        }
                      />
                    </Box>
                  </HStack>
                </VStack>
              </Dialog.Body>

              <Dialog.Footer justifyContent="flex-end" bg="white" gap={2}>
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => {
                    setIsFormOpen(false)
                    setEditingAccesoId(null)
                    setEditEstado("")
                    resetForm()
                  }}
                >
                  {t("accesos.form.cancelButton")}
                </Button>
                <Button
                  type="submit"
                  colorPalette="blue"
                  loading={
                    crearMutation.isPending || actualizarMutation.isPending
                  }
                >
                  {isEditMode
                    ? t("accesos.form.submitEditButton")
                    : t("accesos.form.submitButton")}
                </Button>
              </Dialog.Footer>
            </Box>
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>

      {/* Modal de detalles de acceso */}
      <Dialog.Root
        open={detallesOpen}
        onOpenChange={(details: any) => {
          if (!details.open) {
            setDetallesOpen(false)
            setDetalleAcceso(null)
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
              <Dialog.Title>{t("accesos.detail.title")}</Dialog.Title>
            </Dialog.Header>
            <Dialog.Body maxH="70vh" overflowY="auto">
              {detalleAcceso ? (
                (() => {
                  const direccionDetalle = (direcciones ?? []).find(
                    (d: DireccionRead) =>
                      String(d.id) === String(detalleAcceso.direccion_id),
                  )
                  const propietarioDetalle = direccionDetalle
                    ? cuentaById.get(String(direccionDetalle.cuenta_id))
                    : undefined

                  return (
                    <Box
                      display="grid"
                      gridTemplateColumns={{ base: "1fr", md: "220px 1fr" }}
                      columnGap={6}
                      rowGap={2}
                    >
                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.name")}
                      </Text>
                      <Text>{detalleAcceso.nombre_completo || "—"}</Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.document")}
                      </Text>
                      <Text>{detalleAcceso.numero_documento || "—"}</Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.email")}
                      </Text>
                      <Text>{detalleAcceso.email || "—"}</Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.phone")}
                      </Text>
                      <Text>{detalleAcceso.telefono || "—"}</Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.building")}
                      </Text>
                      <Text>
                        {(edificios ?? []).find(
                          (e: EdificioRead) =>
                            String(e.id) === String(detalleAcceso.edificio_id),
                        )?.nombre ?? String(detalleAcceso.edificio_id)}
                      </Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.address")}
                      </Text>
                      <Text>
                        {formatDireccion(direccionDetalle ?? undefined)}
                      </Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.owner")}
                      </Text>
                      <Text>
                        {formatCuentaNombre(propietarioDetalle) || "—"}
                      </Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.ownerContact")}
                      </Text>
                      <Text>
                        {propietarioDetalle
                          ? `${propietarioDetalle.email || "—"}${
                              (propietarioDetalle as any).telefono
                                ? ` · ${(propietarioDetalle as any).telefono}`
                                : ""
                            }`
                          : "—"}
                      </Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.entry")}
                      </Text>
                      <Text>
                        {formatDateTime(detalleAcceso.fecha_hora_entrada)}
                      </Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.exit")}
                      </Text>
                      <Text>
                        {formatDateTime(detalleAcceso.fecha_hora_salida)}
                      </Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.entryMargin")}
                      </Text>
                      <Text>{detalleAcceso.margen_entrada ?? 0}</Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.exitMargin")}
                      </Text>
                      <Text>{detalleAcceso.margen_salida ?? 0}</Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.companions")}
                      </Text>
                      <Text>{detalleAcceso.num_acompanantes ?? 0}</Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.plate")}
                      </Text>
                      <Text>{detalleAcceso.matricula_vehiculo || "—"}</Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.status")}
                      </Text>
                      <Text>
                        {capitalize(String(detalleAcceso.estado || ""))}
                      </Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.sendToAuthorized")}
                      </Text>
                      <Text>
                        {(detalleAcceso.enviar_autorizado ?? false)
                          ? "Sí"
                          : "No"}
                      </Text>

                      <Text fontWeight="medium">
                        {t("accesos.detail.fields.id")}
                      </Text>
                      <Text>{String(detalleAcceso.id)}</Text>

                      {detalleAcceso.qr_value ? (
                        <>
                          <Text fontWeight="medium">
                            {t("accesos.detail.fields.qr")}
                          </Text>
                          <Box
                            p={2}
                            borderWidth="1px"
                            borderRadius="md"
                            bg="white"
                            w="fit-content"
                          >
                            <QRCode value={detalleAcceso.qr_value} size={128} />
                          </Box>
                        </>
                      ) : null}
                    </Box>
                  )
                })()
              ) : (
                <Text color="gray.600">{t("accesos.detail.noData")}</Text>
              )}
            </Dialog.Body>
            <Dialog.Footer justifyContent="flex-end" bg="white">
              <Button variant="ghost" onClick={() => setDetallesOpen(false)}>
                {t("accesos.detail.closeButton")}
              </Button>
            </Dialog.Footer>
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>

      {/* Diálogo de confirmación para cancelar acceso */}
      <CancelAccesoDialog
        open={cancelDialogOpen}
        acceso={accesoToCancel}
        loading={cancelarMutation.isPending}
        onConfirm={() => {
          if (!accesoToCancel?.id) return
          cancelarMutation.mutate(String(accesoToCancel.id))
        }}
        onClose={() => {
          if (cancelarMutation.isPending) return
          setCancelDialogOpen(false)
          setAccesoToCancel(null)
        }}
      />
    </Container>
  )
}

export default AccesosPage
