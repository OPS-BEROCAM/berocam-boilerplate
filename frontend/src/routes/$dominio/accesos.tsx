import { createFileRoute } from '@tanstack/react-router'

export const Route = createFileRoute('/$dominio/accesos')({
  component: () => <div>Hello /$dominio/accesos!</div>
})
// src/routes/$dominio/accesos.tsx
import React, { useMemo, useState } from "react"
import { createRoute } from "@tanstack/react-router"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { PhoneField } from "@/components/ui/PhoneField"

import {
    Box,
    Button,
    Container,
    Flex,
    Heading,
    HStack,
    VStack,
    Input,
    Switch,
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
} from "react-icons/fi"
import QRCode from "react-qr-code"
import { DominioLayoutRoute } from "./_layout"
import {
    AccesosService,
    EdificiosService,
    DireccionClienteService,
    ClientesService,
    type AccesoCreate,
    type AccesoRead,
    type EdificioRead,
    EstadoAcceso,
    type DireccionClienteRead,
    type ClienteOut,
} from "@/client"
import useCustomToast from "@/hooks/useCustomToast"

export const DominioAccesosRoute = createRoute({
    path: "/accesos",
    getParentRoute: () => DominioLayoutRoute,
    component: AccesosPage,
})

// ===== Helpers =====

// formato completo de dirección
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

const isValidEmail = (email: string): boolean => {
    const trimmed = email.trim()
    if (!trimmed) return false
    // Validación básica de email
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)
}

// nombre + apellido_1 del cliente
const formatClienteNombre = (cliente?: ClienteOut | null): string => {
    if (!cliente) return ""
    const nombre = (cliente.nombre ?? "").trim()
    const apellido1 = (cliente.apellido_1 ?? "").trim()
    const full = [nombre, apellido1].filter(Boolean).join(" ")
    return full || nombre || apellido1 || ""
}

// ====== SearchableSelect genérico (mismo look&feel que órdenes) ======
type Opt = { id: string; descripcion: string; searchableText?: string }

function SearchableSelect({
    label,
    placeholder = "— Seleccionar —",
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
    const [query, setQuery] = useState("")

    const filtered = useMemo(() => {
        const q = query.trim().toLowerCase()
        if (!q) return options
        return options.filter((o) => {
            const t = (o.searchableText ?? o.descripcion ?? "").toLowerCase()
            return t.includes(q)
        })
    }, [query, options])

    const selectedLabel = useMemo(
        () => options.find((o) => String(o.id) === String(value))?.descripcion ?? "",
        [options, value]
    )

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
                                title={selectedLabel || placeholder}
                            >
                                {selectedLabel || placeholder}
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
                                    placeholder="Buscar…"
                                    value={query}
                                    onChange={(e) => setQuery(e.currentTarget.value)}
                                />
                            </HStack>

                            <Box maxH="240px" overflowY="auto" pr={1}>
                                {filtered.length === 0 ? (
                                    <Text color="gray.500" fontSize="sm">
                                        Sin resultados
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
                                    Limpiar
                                </Button>
                                <Popover.CloseTrigger asChild>
                                    <Button size="xs" variant="subtle">
                                        Hecho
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
                        Buscar
                    </Text>
                    <Input
                        placeholder="Nombre, email, documento, matrícula, propietario…"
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
                        Desde (fecha/hora)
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
                        Hasta (fecha/hora)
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
                        label="Edificio"
                        options={edificiosOptions}
                        value={v.edificio_id}
                        onChange={(id) => onChange({ ...v, edificio_id: id })}
                        minW="200px"
                    />
                </Box>

                {/* Estado */}
                <Box maxW="200px" w="100%" overflow="hidden">
                    <SearchableSelect
                        label="Estado"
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
                        <span>Buscar</span>
                    </HStack>
                </Button>
                <Button size="sm" variant="ghost" onClick={onReset}>
                    <HStack gap={2}>
                        <Icon as={FiXCircle} />
                        <span>Limpiar</span>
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
                        <Dialog.Title>Cancelar acceso</Dialog.Title>
                    </Dialog.Header>
                    <Dialog.Body>
                        <Text>
                            ¿Seguro que quieres cancelar el acceso de{" "}
                            <strong>{acceso?.nombre_completo ?? "este usuario"}</strong>? Esta
                            acción no se puede deshacer.
                        </Text>
                    </Dialog.Body>
                    <Dialog.Footer justifyContent="flex-end" gap={2} bg="white">
                        <Button variant="ghost" onClick={onClose}>
                            Mantener acceso
                        </Button>
                        <Button
                            colorPalette="red"
                            onClick={onConfirm}
                            loading={loading}
                        >
                            Sí, cancelar acceso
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

function AccesosPage() {
    const toast = useCustomToast()
    const qc = useQueryClient()

    const [filtersOpen, setFiltersOpen] = useState(true)
    const [draft, setDraft] = useState<FiltersDraft>(DEFAULT_FILTERS)
    const [applied, setApplied] = useState<FiltersDraft>(DEFAULT_FILTERS)

    const [form, setForm] = useState<AccesoCreate>(DEFAULT_FORM)

    const [ultimoAcceso, setUltimoAcceso] = useState<AccesoRead | null>(null)
    const [isFormOpen, setIsFormOpen] = useState(false)

    const [accesoToCancel, setAccesoToCancel] = useState<AccesoRead | null>(null)
    const [cancelDialogOpen, setCancelDialogOpen] = useState(false)

    // modal de detalles
    const [detallesOpen, setDetallesOpen] = useState(false)
    const [detalleAcceso, setDetalleAcceso] = useState<AccesoRead | null>(null)

    const { data: edificios, isLoading: loadingEdificios } = useQuery({
        queryKey: ["edificios"],
        queryFn: () => EdificiosService.edificiosListarEdificios(),
    })

    const { data: direcciones, isLoading: loadingDirecciones } = useQuery({
        queryKey: ["direcciones"],
        queryFn: () =>
            DireccionClienteService.direccionClienteListarDirecciones(),
    })

    const { data: clientes } = useQuery({
        queryKey: ["clientes"],
        queryFn: () => ClientesService.clientesListarClientes(),
    })

    const { data: accesos, isLoading, error, refetch, isFetching } = useQuery({
        queryKey: ["accesos", applied],
        queryFn: () =>
            AccesosService.accesosBuscarAccesos(
                applied.desde || undefined,
                applied.hasta || undefined,
                applied.edificio_id || undefined,
                (applied.estado || undefined) as EstadoAcceso | undefined,
                applied.q || undefined
            ),
    })

    const edificiosOptions: Opt[] = useMemo(
        () => [
            { id: "", descripcion: "Todos los edificios" },
            ...((edificios ?? []) as EdificioRead[]).map((e) => ({
                id: String(e.id),
                descripcion: e.nombre || String(e.id),
            })),
        ],
        [edificios]
    )

    const edificiosFormOptions: Opt[] = useMemo(
        () =>
            ((edificios ?? []) as EdificioRead[]).map((e) => ({
                id: String(e.id),
                descripcion: e.nombre || String(e.id),
            })),
        [edificios]
    )

    const estadosOptions: Opt[] = useMemo(
        () => [
            { id: "", descripcion: "Todos los estados" },
            ...Object.values(EstadoAcceso).map((est) => ({
                id: String(est),
                descripcion: String(est),
            })),
        ],
        []
    )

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
            const cliente = clienteById.get(String(d.cliente_id))
            const clienteNombre = formatClienteNombre(cliente)
            const clienteEmail = cliente?.email ?? ""
            const clienteTelefono = (cliente as any)?.telefono ?? ""
            const searchableText = [
                direccionLabel,
                clienteNombre,
                clienteEmail,
                clienteTelefono,
            ]
                .filter(Boolean)
                .join(" ")

            return {
                id: String(d.id),
                descripcion: direccionLabel,
                searchableText,
            }
        })
    }, [direcciones, clienteById])

    const direccionSeleccionada = useMemo(() => {
        if (!form.direccion_id) return null
        return direccionById.get(String(form.direccion_id)) ?? null
    }, [form.direccion_id, direccionById])

    const propietarioSeleccionado = useMemo(() => {
        if (!direccionSeleccionada) return null
        const cli = clienteById.get(String(direccionSeleccionada.cliente_id))
        return cli ?? null
    }, [direccionSeleccionada, clienteById])

    const filteredAccesos: AccesoRead[] = useMemo(() => {
        if (!accesos) return []
        const q = (applied.q ?? "").trim().toLowerCase()
        if (!q) return accesos

        return accesos.filter((a: AccesoRead) => {
            const direccion = a.direccion_id
                ? direccionById.get(String(a.direccion_id))
                : undefined
            const propietario = direccion
                ? clienteById.get(String(direccion.cliente_id))
                : undefined

            const texto = [
                a.nombre_completo,
                a.email,
                a.telefono,
                a.numero_documento,
                a.matricula_vehiculo,
                formatClienteNombre(propietario),
                propietario?.email,
                (propietario as any)?.telefono,
            ]
                .filter(Boolean)
                .join(" ")
                .toLowerCase()

            return texto.includes(q)
        })
    }, [accesos, applied.q, direccionById, clienteById])

    const onChangeForm = (field: keyof AccesoCreate, value: any) => {
        setForm((f) => ({ ...f, [field]: value }))
    }

    const resetForm = () => setForm(DEFAULT_FORM)

    const crearMutation = useMutation({
        mutationFn: (payload: AccesoCreate) =>
            AccesosService.accesosCrearAcceso(payload),
        onSuccess: (data) => {
            setUltimoAcceso(data)
            toast.showSuccessToast("Acceso creado correctamente")
            qc.invalidateQueries({ queryKey: ["accesos"] })
            resetForm()
            setIsFormOpen(false)
        },
        onError: () =>
            toast.showErrorToast(
                "No se ha podido crear el acceso" + (error?.message ?? "")
            ),
    })

    // actualizar estado a "cancelado"
    const cancelarMutation = useMutation({
        mutationFn: (id: string) =>
            AccesosService.accesosCancelarAcceso(id),
        onSuccess: () => {
            toast.showSuccessToast("Acceso cancelado correctamente")
            qc.invalidateQueries({ queryKey: ["accesos"] })
        },
        onError: () => toast.showErrorToast("No se ha podido cancelar el acceso"),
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
        } = form

        if (
            !edificio_id ||
            !direccion_id ||
            !nombre_completo ||
            !fecha_hora_entrada ||
            !fecha_hora_salida
        ) {
            toast.showErrorToast("Faltan datos obligatorios")
            return
        }

        const emailTrim = (email ?? "").trim()
        const telefonoTrim = (telefono ?? "").trim()

        if (enviar_autorizado) {
            // Obligatorio al menos uno
            if (!emailTrim && !telefonoTrim) {
                toast.showErrorToast(
                    "Para enviar directamente al autorizado, indica al menos email o teléfono."
                )
                return
            }
            // Si hay email, debe ser válido
            if (emailTrim && !isValidEmail(emailTrim)) {
                toast.showErrorToast("El email autorizado no tiene un formato válido.")
                return
            }
        } else {
            // Si NO se envía pero hay email, validamos formato igualmente
            if (emailTrim && !isValidEmail(emailTrim)) {
                toast.showErrorToast("El email autorizado no tiene un formato válido.")
                return
            }
        }

        crearMutation.mutate({
            ...form,
            email: emailTrim || undefined,
            telefono: telefonoTrim || undefined,
        })
    }

    const applyFilters = () => setApplied(draft)
    const resetFilters = () => {
        setDraft(DEFAULT_FILTERS)
        setApplied(DEFAULT_FILTERS)
    }

    const formatDateTime = (s?: string | null) =>
        s ? new Date(s).toLocaleString() : "—"

    return (
        <Container maxW="full" pb={6}>
            <HStack justify="space-between" mb={2}>
                <Heading size="lg">Gestión de accesos</Heading>
                <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => setFiltersOpen((v) => !v)}
                >
                    <HStack gap={2}>
                        <Icon as={filtersOpen ? FiEyeOff : FiEye} />
                        <span>{filtersOpen ? "Ocultar filtros" : "Mostrar filtros"}</span>
                    </HStack>
                </Button>
            </HStack>

            <Text mb={4}>
                Busca, filtra y gestiona accesos autorizados. Desde aquí puedes crear
                nuevas solicitudes y ver los accesos existentes.
            </Text>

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
                    onClick={() => {
                        resetForm()
                        setIsFormOpen(true)
                    }}
                >
                    <HStack gap={2}>
                        <Icon as={FiFilePlus} />
                        <span>Nueva solicitud de acceso</span>
                    </HStack>
                </Button>
                <Button onClick={() => refetch()} loading={isFetching} size="sm">
                    <HStack gap={2}>
                        <Icon as={FiRefreshCcw} />
                        <span>Refrescar</span>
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
                    Error cargando accesos.
                </Box>
            ) : (
                <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden">
                    <Table.Root size="sm">
                        <Table.Header>
                            <Table.Row>
                                <Table.ColumnHeader>Nombre</Table.ColumnHeader>
                                <Table.ColumnHeader>Edificio</Table.ColumnHeader>
                                <Table.ColumnHeader>Propietario</Table.ColumnHeader>
                                <Table.ColumnHeader>Entrada</Table.ColumnHeader>
                                <Table.ColumnHeader>Salida</Table.ColumnHeader>
                                <Table.ColumnHeader>Acompañantes</Table.ColumnHeader>
                                <Table.ColumnHeader>Matrícula</Table.ColumnHeader>
                                <Table.ColumnHeader>Estado</Table.ColumnHeader>
                                <Table.ColumnHeader>Acciones</Table.ColumnHeader>
                            </Table.Row>
                        </Table.Header>
                        <Table.Body>
                            {filteredAccesos.map((a: AccesoRead) => {
                                const edificioNombre =
                                    (edificios ?? []).find(
                                        (e: EdificioRead) =>
                                            String(e.id) === String(a.edificio_id)
                                    )?.nombre ?? String(a.edificio_id)

                                const estado = String(a.estado || "")
                                const estadoLower = estado.toLowerCase()
                                const estadoColor =
                                    accesoEstadoColors[estadoLower] ?? "gray.100"

                                const direccion = a.direccion_id
                                    ? direccionById.get(String(a.direccion_id))
                                    : undefined
                                const propietario = direccion
                                    ? clienteById.get(String(direccion.cliente_id))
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
                                                        {formatClienteNombre(propietario)}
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
                                                        <span>Ver</span>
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
                                                        <span>Cancelar acceso</span>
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
                            <Text color="gray.600">No hay accesos.</Text>
                        </Box>
                    )}
                </Box>
            )}

            {/* Último acceso creado + QR */}
            {ultimoAcceso && ultimoAcceso.qr_value && (
                <Box mt={6}>
                    <Heading size="sm" mb={2}>
                        Último acceso creado – QR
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
                            URL del QR para compartir:{" "}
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
                                <Dialog.Title>Nueva solicitud de acceso</Dialog.Title>
                            </Dialog.Header>

                            <Dialog.Body maxH="70vh" overflowY="auto">
                                <VStack align="stretch" gap={3}>
                                    <Box>
                                        <Text mb={1} fontWeight="medium">
                                            Edificio / instalación *
                                        </Text>
                                        {loadingEdificios ? (
                                            <Spinner size="sm" />
                                        ) : (
                                            <SearchableSelect
                                                placeholder="Selecciona edificio"
                                                options={edificiosFormOptions}
                                                value={form.edificio_id ?? ""}
                                                onChange={(id) => onChangeForm("edificio_id", id)}
                                                minW="100%"
                                            />
                                        )}
                                    </Box>

                                    <Box>
                                        <Text mb={1} fontWeight="medium">
                                            Dirección *
                                        </Text>
                                        {loadingDirecciones ? (
                                            <Spinner size="sm" />
                                        ) : (
                                            <SearchableSelect
                                                placeholder="Selecciona dirección"
                                                options={direccionesOptions}
                                                value={form.direccion_id ?? ""}
                                                onChange={(id) => onChangeForm("direccion_id", id)}
                                                minW="100%"
                                            />
                                        )}

                                        {direccionSeleccionada && (
                                            <Box mt={2} fontSize="sm" color="gray.600">
                                                <Text>
                                                    <strong>Propietario:</strong>{" "}
                                                    {formatClienteNombre(propietarioSeleccionado) ||
                                                        "—"}
                                                </Text>
                                                <Text>
                                                    <strong>Email / teléfono:</strong>{" "}
                                                    {propietarioSeleccionado
                                                        ? `${propietarioSeleccionado.email || "—"}${
                                                              (propietarioSeleccionado as any)
                                                                  .telefono
                                                                  ? ` · ${(propietarioSeleccionado as any).telefono}`
                                                                  : ""
                                                          }`
                                                        : "—"}
                                                </Text>
                                                <Text mt={1} fontSize="xs" color="gray.500">
                                                    Se notificará al propietario (email y, si procede,
                                                    WhatsApp al teléfono) al crear el acceso.
                                                </Text>
                                            </Box>
                                        )}
                                    </Box>

                                    <Box>
                                        <Text mb={1} fontWeight="medium">
                                            Nombre completo autorizado *
                                        </Text>
                                        <Input
                                            value={form.nombre_completo}
                                            onChange={(
                                                e: React.ChangeEvent<HTMLInputElement>
                                            ) =>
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
                                                    details.checked === true
                                                )
                                            }
                                        >
                                            <Switch.HiddenInput />
                                            <Switch.Control>
                                                <Switch.Thumb />
                                            </Switch.Control>
                                            <Switch.Label>
                                                Enviar directamente al autorizado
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
                                                    Email autorizado
                                                    {form.enviar_autorizado
                                                        ? " * (al menos uno de los dos)"
                                                        : ""}
                                                </Text>
                                                <Input
                                                    type="email"
                                                    value={form.email ?? ""}
                                                    onChange={(
                                                        e: React.ChangeEvent<HTMLInputElement>
                                                    ) =>
                                                        onChangeForm("email", e.target.value)
                                                    }
                                                />
                                            </Box>
                                            <Box flex="1">
                                                <PhoneField
                                                    label="Teléfono autorizado"
                                                    defaultCountry="do"
                                                    value={form.telefono ?? ""}
                                                    onChange={(val) =>
                                                        onChangeForm("telefono", val)
                                                    }
                                                />
                                            </Box>
                                        </HStack>
                                    </Box>

                                    <Box>
                                        <Text mb={1} fontWeight="medium">
                                            Nº documento
                                        </Text>
                                        <Input
                                            value={form.numero_documento ?? ""}
                                            onChange={(
                                                e: React.ChangeEvent<HTMLInputElement>
                                            ) =>
                                                onChangeForm("numero_documento", e.target.value)
                                            }
                                        />
                                    </Box>

                                    <HStack>
                                        <Box flex="1">
                                            <Text mb={1} fontWeight="medium">
                                                Fecha/hora entrada *
                                            </Text>
                                            <Input
                                                type="datetime-local"
                                                value={form.fecha_hora_entrada}
                                                onChange={(
                                                    e: React.ChangeEvent<HTMLInputElement>
                                                ) =>
                                                    onChangeForm(
                                                        "fecha_hora_entrada",
                                                        e.target.value
                                                    )
                                                }
                                            />
                                        </Box>
                                        <Box flex="1">
                                            <Text mb={1} fontWeight="medium">
                                                Fecha/hora salida *
                                            </Text>
                                            <Input
                                                type="datetime-local"
                                                value={form.fecha_hora_salida}
                                                onChange={(
                                                    e: React.ChangeEvent<HTMLInputElement>
                                                ) =>
                                                    onChangeForm(
                                                        "fecha_hora_salida",
                                                        e.target.value
                                                    )
                                                }
                                            />
                                        </Box>
                                    </HStack>

                                    <HStack>
                                        <Box flex="1">
                                            <Text mb={1} fontWeight="medium">
                                                Margen entrada (min)
                                            </Text>
                                            <Input
                                                type="number"
                                                value={form.margen_entrada ?? 0}
                                                onChange={(
                                                    e: React.ChangeEvent<HTMLInputElement>
                                                ) =>
                                                    onChangeForm(
                                                        "margen_entrada",
                                                        Number(e.target.value) || 0
                                                    )
                                                }
                                            />
                                        </Box>
                                        <Box flex="1">
                                            <Text mb={1} fontWeight="medium">
                                                Margen salida (min)
                                            </Text>
                                            <Input
                                                type="number"
                                                value={form.margen_salida ?? 0}
                                                onChange={(
                                                    e: React.ChangeEvent<HTMLInputElement>
                                                ) =>
                                                    onChangeForm(
                                                        "margen_salida",
                                                        Number(e.target.value) || 0
                                                    )
                                                }
                                            />
                                        </Box>
                                    </HStack>

                                    <HStack>
                                        <Box flex="1">
                                            <Text mb={1} fontWeight="medium">
                                                Nº acompañantes
                                            </Text>
                                            <Input
                                                type="number"
                                                value={form.num_acompanantes ?? 0}
                                                onChange={(
                                                    e: React.ChangeEvent<HTMLInputElement>
                                                ) =>
                                                    onChangeForm(
                                                        "num_acompanantes",
                                                        Number(e.target.value) || 0
                                                    )
                                                }
                                            />
                                        </Box>
                                        <Box flex="1">
                                            <Text mb={1} fontWeight="medium">
                                                Matrícula vehículo
                                            </Text>
                                            <Input
                                                value={form.matricula_vehiculo ?? ""}
                                                onChange={(
                                                    e: React.ChangeEvent<HTMLInputElement>
                                                ) =>
                                                    onChangeForm(
                                                        "matricula_vehiculo",
                                                        e.target.value
                                                    )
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
                                        resetForm()
                                    }}
                                >
                                    Cancelar
                                </Button>
                                <Button
                                    type="submit"
                                    colorPalette="blue"
                                    loading={crearMutation.isPending}
                                >
                                    Crear acceso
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
                            <Dialog.Title>Detalle del acceso</Dialog.Title>
                        </Dialog.Header>
                        <Dialog.Body maxH="70vh" overflowY="auto">
                            {detalleAcceso ? (() => {
                                const direccionDetalle = (direcciones ?? []).find(
                                    (d: DireccionClienteRead) =>
                                        String(d.id) === String(detalleAcceso.direccion_id)
                                )
                                const propietarioDetalle = direccionDetalle
                                    ? clienteById.get(String(direccionDetalle.cliente_id))
                                    : undefined

                                return (
                                    <Box
                                        display="grid"
                                        gridTemplateColumns={{ base: "1fr", md: "220px 1fr" }}
                                        columnGap={6}
                                        rowGap={2}
                                    >
                                        <Text fontWeight="medium">Nombre</Text>
                                        <Text>{detalleAcceso.nombre_completo || "—"}</Text>

                                        <Text fontWeight="medium">Documento</Text>
                                        <Text>{detalleAcceso.numero_documento || "—"}</Text>

                                        <Text fontWeight="medium">Email</Text>
                                        <Text>{detalleAcceso.email || "—"}</Text>

                                        <Text fontWeight="medium">Teléfono</Text>
                                        <Text>{detalleAcceso.telefono || "—"}</Text>

                                        <Text fontWeight="medium">Edificio</Text>
                                        <Text>
                                            {(edificios ?? []).find(
                                                (e: EdificioRead) =>
                                                    String(e.id) ===
                                                    String(detalleAcceso.edificio_id)
                                            )?.nombre ?? String(detalleAcceso.edificio_id)}
                                        </Text>

                                        <Text fontWeight="medium">Dirección</Text>
                                        <Text>
                                            {formatDireccion(
                                                direccionDetalle ?? undefined
                                            )}
                                        </Text>

                                        <Text fontWeight="medium">Propietario</Text>
                                        <Text>
                                            {formatClienteNombre(propietarioDetalle) || "—"}
                                        </Text>

                                        <Text fontWeight="medium">
                                            Email / teléfono propietario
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

                                        <Text fontWeight="medium">Entrada</Text>
                                        <Text>
                                            {formatDateTime(detalleAcceso.fecha_hora_entrada)}
                                        </Text>

                                        <Text fontWeight="medium">Salida</Text>
                                        <Text>
                                            {formatDateTime(detalleAcceso.fecha_hora_salida)}
                                        </Text>

                                        <Text fontWeight="medium">Margen entrada (min)</Text>
                                        <Text>{detalleAcceso.margen_entrada ?? 0}</Text>

                                        <Text fontWeight="medium">Margen salida (min)</Text>
                                        <Text>{detalleAcceso.margen_salida ?? 0}</Text>

                                        <Text fontWeight="medium">Acompañantes</Text>
                                        <Text>{detalleAcceso.num_acompanantes ?? 0}</Text>

                                        <Text fontWeight="medium">Matrícula</Text>
                                        <Text>{detalleAcceso.matricula_vehiculo || "—"}</Text>

                                        <Text fontWeight="medium">Estado</Text>
                                        <Text>{capitalize(String(detalleAcceso.estado || ""))}</Text>

                                        <Text fontWeight="medium">Enviar al autorizado</Text>
                                        <Text>
                                            {(detalleAcceso.enviar_autorizado ?? false) ? "Sí" : "No"}
                                        </Text>

                                        <Text fontWeight="medium">ID</Text>
                                        <Text>{String(detalleAcceso.id)}</Text>

                                        {detalleAcceso.qr_value ? (
                                            <>
                                                <Text fontWeight="medium">QR</Text>
                                                <Box
                                                    p={2}
                                                    borderWidth="1px"
                                                    borderRadius="md"
                                                    bg="white"
                                                    w="fit-content"
                                                >
                                                    <QRCode
                                                        value={detalleAcceso.qr_value}
                                                        size={128}
                                                    />
                                                </Box>
                                            </>
                                        ) : null}
                                    </Box>
                                )
                            })() : (
                                <Text color="gray.600">Sin datos.</Text>
                            )}
                        </Dialog.Body>
                        <Dialog.Footer justifyContent="flex-end" bg="white">
                            <Button variant="ghost" onClick={() => setDetallesOpen(false)}>
                                Cerrar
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
