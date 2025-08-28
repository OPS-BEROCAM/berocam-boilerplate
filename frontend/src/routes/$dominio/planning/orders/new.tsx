// =============================
// src/routes/$dominio/planning/orders/new.tsx
// Wizard: Usuario → Cliente → Dirección → Servicios → Agenda (+ modal asignación)
// =============================

import { createRoute, useNavigate } from "@tanstack/react-router"
import { DominioLayoutRoute } from "../../_layout"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
    chakra, Box, Button, Container, Heading, HStack, VStack, Input, Spinner, Text,
    Tabs, Table, Tag, Alert, Flex
} from "@chakra-ui/react"
import {
    UsersService,
    DireccionClienteService,
    ServiciosService,
    OrdenServicioService,
    type OrdenServicioCreate,
    ZonasGeograficasService,
    OpenAPI
} from "@/client"
import { ClienteModal } from "@/components/Clientes/ClientesModal"
import { Field } from "@/components/ui/field"
import React, { useEffect, useMemo, useState } from "react"
import useCustomToast from "@/hooks/useCustomToast"
import { useDominio } from "@/hooks/useDominio"

const CSelect = chakra("select")
type UUID = string

// === helpers dinero/total ===
const money = (n?: number) =>
    typeof n === "number" && isFinite(n)
        ? n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
        : "0.00"

const calcTotal = (cantidad: number, unit: number) =>
    Number.isFinite(cantidad) && Number.isFinite(unit) ? +(cantidad * unit).toFixed(2) : 0

// Tipo local de línea del wizard (incluye precio_unitario y total)
type Linea = {
    servicio_id: string
    cantidad: number
    descripcion?: string
    precio_unitario: number
    total: number
}

// --- helper: escoger servicio base de mayor duración ---
function pickServicioBase(lineas: Linea[], catalogoServicios: any[]): string {
    if (!lineas?.length) return ""
    let bestId = lineas[0].servicio_id
    let bestDur = -1
    for (const l of lineas) {
        const s = (catalogoServicios || []).find((x: any) => String(x.id) === l.servicio_id)
        const d =
            Number(
                s?.duracion_total ??
                s?.duracion ??
                s?.duracion_minutos ??
                s?.minutos ??
                s?.tiempo_estimado ??
                s?.tiempo ??
                0
            ) || 0
        if (d > bestDur) {
            bestDur = d
            bestId = l.servicio_id
        }
    }
    return bestId
}

export const DominioPlanningOrdersNewRoute = createRoute({
    path: "/planning/orders/new",
    getParentRoute: () => DominioLayoutRoute,
    component: OrderWizardPage,
})

function OrderWizardPage() {
    const dominio = useDominio()
    const navigate = useNavigate()
    const qc = useQueryClient()
    const { showSuccessToast, showErrorToast } = useCustomToast()

    // -------------------
    // PASO 1: USUARIO
    // -------------------
    const {
        data: usersResp,
        isLoading: loadingUsuarios,
        error: errorUsuarios,
    } = useQuery({
        queryKey: ["usuarios", 0, 200],
        queryFn: () => UsersService.usersReadUsers(0, 200),
        staleTime: 60_000,
    })

    const usuarios: any[] = useMemo(() => {
        const d: any = usersResp
        const arr: any[] = d?.data ?? d?.users ?? (Array.isArray(d) ? d : [])
        const m = new Map<string, any>()
        for (const u of arr) m.set(String(u.id), u)
        return Array.from(m.values())
    }, [usersResp])

    const [userId, setUserId] = useState<string>("")

    // -------------------
    // PASO 2: CLIENTE ligado al usuario
    // -------------------
    const {
        data: clientesDeUsuario = [],
        isFetching: fetchingClientes,
    } = useQuery({
        queryKey: ["clientesByUser", userId],
        enabled: !!userId,
        queryFn: ({ queryKey }) => {
            const _userId = queryKey[1] as string
            return UsersService.usersGetClientesPorUsuario(_userId)
        },
    })

    const [clienteId, setClienteId] = useState<string>("")
    const [clienteModalOpen, setClienteModalOpen] = useState(false)

    // -------------------
    // PASO 3: DIRECCIÓN (por cliente)
    // -------------------
    const {
        data: direcciones = [],
        isFetching: fetchingDirs,
        refetch: refetchDirs,
    } = useQuery({
        queryKey: ["direcciones", clienteId],
        enabled: !!clienteId,
        queryFn: () => DireccionClienteService.direccionClienteListarDireccionesPorCliente(clienteId),
    })

    const [direccionId, setDireccionId] = useState<string>("")
    const [nuevaDireccionEtiqueta, setNuevaDireccionEtiqueta] = useState("")
    const [nuevaCalle, setNuevaCalle] = useState("")
    const [nuevoNumero, setNuevoNumero] = useState("")
    const [nuevaCiudad, setNuevaCiudad] = useState("")
    const [nuevaProvincia, setNuevaProvincia] = useState("")
    const [nuevaCP, setNuevaCP] = useState("")

    const crearDireccion = useMutation({
        mutationFn: async () => {
            const numero = parseInt((nuevoNumero || "").trim(), 10)
            if (Number.isNaN(numero)) {
                throw new Error("El Nº de calle debe ser numérico")
            }

            return DireccionClienteService.direccionClienteCrearDireccion({
                cliente_id: clienteId,
                etiqueta: (nuevaDireccionEtiqueta || "").trim() || null,
                calle: (nuevaCalle || "").trim() || null,
                numero_calle: numero,
                poblacion: (nuevaCiudad || "").trim() || null,
                provincia: (nuevaProvincia || "").trim() || null,
                codigo_postal: (nuevaCP || "").trim() || null,
            })
        },
        onSuccess: () => {
            showSuccessToast("Dirección creada")
            refetchDirs()
        },
        onError: (e: any) => {
            const msg = e?.body?.detail?.[0]?.msg || "No se pudo crear la dirección"
            showErrorToast(msg)
            console.error(e)
        },
    })

    // -------------------
    // PASO 4: SERVICIOS
    // -------------------
    const { data: servicios = [] } = useQuery({
        queryKey: ["servicios"],
        queryFn: () => ServiciosService.serviciosListarServicios(),
        staleTime: 5 * 60_000,
    })

    const [lineas, setLineas] = useState<Linea[]>([])
    const addLinea = (l: Linea) => setLineas((prev) => [...prev, l])
    const removeLinea = (idx: number) => setLineas((prev) => prev.filter((_, i) => i !== idx))


    // -------------------
    // PASO 5: Preselección de Agenda (usada para el modal)
    // -------------------
    const { data: zonas, isLoading: loadingZonas } = useQuery({
        queryKey: ["zonas"],
        queryFn: () => ZonasGeograficasService.zonasGeograficasListarZonas(),
        staleTime: 5 * 60_000,
    })

    const [zonaId, setZonaId] = useState<string>("")
    const [fecha, setFecha] = useState<string>(new Date().toISOString().slice(0, 10))
    const [hora, setHora] = useState<string>("")

    // servicio base editable (por defecto, el de mayor duración entre las líneas)
    const [servicioBaseId, setServicioBaseId] = useState<string>("")
    useEffect(() => {
        if (lineas.length === 0) {
            setServicioBaseId("")
            setHora("")
            return
        }
        setServicioBaseId(prev =>
            prev && lineas.some(l => l.servicio_id === prev)
                ? prev
                : pickServicioBase(lineas, servicios as any[])
        )
    }, [lineas, servicios])

    const zonaOptions = useMemo(
        () => [{ id: "", descripcion: "Selecciona una zona" }, ...(zonas ?? []).map((z: any) => ({ id: String(z.id), descripcion: z.nombre }))],
        [zonas]
    )

    const servicioBaseOptions = useMemo(() => {
        const items = lineas.map(l => {
            const s = (servicios as any[]).find(x => String(x.id) === l.servicio_id)
            return { id: l.servicio_id, descripcion: s?.nombre ?? l.servicio_id }
        })
        const map = new Map(items.map(i => [i.id, i]))
        return [{ id: "", descripcion: "Selecciona servicio base" }, ...Array.from(map.values())]
    }, [lineas, servicios])

    // Horas disponibles (zona + servicio base + fecha)
    const [loadingHoras, setLoadingHoras] = useState(false)
    const [horaOptions, setHoraOptions] = useState<{ id: string; descripcion: string }[]>([
        { id: "", descripcion: "Selecciona una hora" },
    ])

    useEffect(() => {
        if (!zonaId || !servicioBaseId || !fecha) {
            setHoraOptions([{ id: "", descripcion: "Selecciona una hora" }])
            setHora("")
            return
        }
        let cancel = false
            ; (async () => {
                setLoadingHoras(true)
                try {
                    const base: string = (OpenAPI as any)?.BASE || ""
                    const endpoint = `${base.replace(/\/$/, "")}/disponibilidad/`

                    const params = new URLSearchParams()
                    params.set("zona_id", zonaId)
                    params.set("fecha", fecha)
                    params.set("tipo_servicio_id", servicioBaseId)

                    const res = await fetch(`${endpoint}?${params.toString()}`, {
                        credentials: (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin",
                    })

                    const ct = res.headers.get("content-type") || ""
                    const bodyText = await res.text().catch(() => "")
                    if (!res.ok) throw new Error(bodyText || `Error ${res.status}`)
                    if (!ct.includes("application/json")) throw new Error("Respuesta no JSON")
                    const data = JSON.parse(bodyText)

                    const toHHmm = (t: any) => (typeof t === "string" ? t.slice(0, 5) : String(t).slice(0, 5))
                    const slots = Array.isArray(data?.slots)
                        ? data.slots
                            .filter((s: any) => s.capacidad_cumplida)
                            .map((s: any) => ({
                                hora_inicio: toHHmm(s.hora_inicio),
                                hora_fin: toHHmm(s.hora_fin),
                                estado: s.motivos && s.motivos.length ? "advertencia" : "valido",
                            }))
                        : Array.isArray(data?.disponibilidad)
                            ? data.disponibilidad
                            : []

                    const options = (slots as any[]).map((b: any) => ({
                        id: String(b.hora_inicio),
                        descripcion: b.estado === "advertencia" ? `${b.hora_inicio} (advertencia)` : b.hora_inicio,
                    }))

                    const finalOpts = [{ id: "", descripcion: "Selecciona una hora" }, ...options]
                    if (!cancel) setHoraOptions(finalOpts)
                } catch (e) {
                    console.error("Error consultando disponibilidad", e)
                    if (!cancel) setHoraOptions([{ id: "", descripcion: "Selecciona una hora" }])
                } finally {
                    if (!cancel) setLoadingHoras(false)
                }
            })()
        return () => { cancel = true }
    }, [zonaId, servicioBaseId, fecha])

    // -------------------
    // Crear orden
    // -------------------

    const crearOrden = useMutation({
        mutationFn: async () => {
            const horaISO = hora && hora.length === 5 ? `${hora}:00` : (hora || "08:00:00")
            const payload: OrdenServicioCreate = {
                cliente_id: clienteId as UUID,
                direccion_id: direccionId as UUID,
                observaciones: null,
                fecha,
                hora_inicio: horaISO as any, // HH:mm:ss
                zona_id: zonaId as UUID,
                detalles: lineas.map((l) => ({
                    servicio_id: l.servicio_id as UUID,
                    cantidad: l.cantidad,
                    descripcion: l.descripcion ?? null,
                    precio_unitario: l.precio_unitario ?? 0,
                    total: +((l.cantidad || 0) * (l.precio_unitario || 0)).toFixed(2),
                })) as any,
            }
            return OrdenServicioService.ordenServicioCrearOrdenServicio(payload, false)
        },
        onSuccess: (o: any) => {
            showSuccessToast("Orden creada")
            navigate({
                to: "/$dominio/planning/orders/$id",
                params: { dominio: dominio!, id: String(o.id) },
            })
        },
        onError: (e: any) => {
            const serverDetail =
                e?.body?.detail ??
                e?.body?.detail?.[0]?.msg ??
                e?.message ??
                "No se pudo crear la orden"

            // Mensaje específico si es conflicto
            if (e?.status === 409) {
                showErrorToast(
                    "Conflicto de asignación. Cambia zona/fecha/hora."
                )
            } else {
                showErrorToast(serverDetail)
            }
            console.error("Error creando orden:", e)
        },
    })

    // Exigimos agenda rellena para evitar 422 en el esquema
    const canCreate =
        !!userId &&
        !!clienteId &&
        !!direccionId &&
        lineas.length > 0 &&
        !!zonaId &&
        !!fecha &&
        !!hora

    // =================== UI ===================
    return (
        <Container maxW="full" py={6}>
            <Heading size="lg" mb={2}>Nueva Orden</Heading>
            <Text mb={4}>Usuario → Cliente → Dirección → Servicios → Agenda.</Text>

            <Tabs.Root defaultValue="usuario" variant="subtle">
                <Tabs.List>
                    <Tabs.Trigger value="usuario">Usuario</Tabs.Trigger>
                    <Tabs.Trigger value="cliente" disabled={!userId}>Cliente</Tabs.Trigger>
                    <Tabs.Trigger value="direccion" disabled={!clienteId}>Dirección</Tabs.Trigger>
                    <Tabs.Trigger value="servicios" disabled={!clienteId || !direccionId}>Servicios</Tabs.Trigger>
                    <Tabs.Trigger
                        value="agenda"
                        disabled={!userId || !clienteId || !direccionId || lineas.length === 0}
                    >
                        Agenda
                    </Tabs.Trigger>
                </Tabs.List>

                {/* Paso 1: Usuario */}
                <Tabs.Content value="usuario">
                    <Box borderWidth="1px" borderRadius="lg" p={4} bg="white">
                        {errorUsuarios ? (
                            <Alert.Root status="error" mb={3}>
                                <Alert.Indicator />
                                <Alert.Description>
                                    {(errorUsuarios as any)?.response?.status === 403
                                        ? "No tienes permisos para listar usuarios."
                                        : "Error cargando usuarios."}
                                </Alert.Description>
                            </Alert.Root>
                        ) : loadingUsuarios ? (
                            <Spinner />
                        ) : (
                            <>
                                <Heading size="sm" mb={2}>Seleccionar usuario</Heading>
                                <HStack gap={2} wrap="wrap">
                                    <CSelect
                                        value={userId}
                                        onChange={(e) => {
                                            setUserId(e.target.value)
                                            setClienteId("")
                                            setDireccionId("")
                                        }}
                                        maxW="xs"
                                    >
                                        <option value="">— Seleccionar —</option>
                                        {usuarios.map((u: any) => (
                                            <option key={u.id} value={u.id}>
                                                {u.full_name ?? u.name ?? u.email ?? u.username ?? u.id}
                                            </option>
                                        ))}
                                    </CSelect>
                                    <Button variant="subtle" onClick={() => setUserId("")}>Limpiar</Button>
                                </HStack>
                            </>
                        )}
                    </Box>
                </Tabs.Content>

                {/* Paso 2: Cliente */}
                <Tabs.Content value="cliente">
                    <Box borderWidth="1px" borderRadius="lg" p={4} bg="white">
                        {!userId ? (
                            <Text>Selecciona un usuario primero.</Text>
                        ) : (
                            <>
                                <Heading size="sm" mb={2}>Cliente del usuario</Heading>
                                {fetchingClientes ? (
                                    <Spinner />
                                ) : clientesDeUsuario.length > 0 ? (
                                    <HStack gap={2} wrap="wrap" mb={3}>
                                        <CSelect
                                            value={clienteId}
                                            onChange={(e) => {
                                                setClienteId(e.target.value)
                                                setDireccionId("")
                                            }}
                                            maxW="xs"
                                        >
                                            <option value="">— Seleccionar —</option>
                                            {clientesDeUsuario.map((c: any) => (
                                                <option key={c.id} value={c.id}>
                                                    {c.nombre ?? c.numero_documento ?? c.email ?? c.id}
                                                </option>
                                            ))}
                                        </CSelect>
                                        <Button variant="subtle" onClick={() => setClienteId("")}>Limpiar</Button>
                                        <Button onClick={() => setClienteModalOpen(true)}>Nuevo cliente…</Button>
                                    </HStack>
                                ) : (
                                    <HStack gap={3}>
                                        <Text color="fg.muted">Este usuario aún no tiene clientes asociados.</Text>
                                        <Button onClick={() => setClienteModalOpen(true)}>Nuevo cliente…</Button>
                                    </HStack>
                                )}

                                <ClienteModal
                                    isOpen={clienteModalOpen}
                                    onClose={() => {
                                        setClienteModalOpen(false)
                                        if (userId) {
                                            qc.invalidateQueries({ queryKey: ["clientesByUser", userId] })
                                        }
                                    }}
                                />
                            </>
                        )}
                    </Box>
                </Tabs.Content>

                {/* Paso 3: Dirección */}
                <Tabs.Content value="direccion">
                    <Box borderWidth="1px" borderRadius="lg" p={4} bg="white">
                        {!clienteId ? (
                            <Text>Selecciona un cliente primero.</Text>
                        ) : (
                            <>
                                <Heading size="sm" mb={2}>Seleccionar dirección</Heading>
                                {fetchingDirs ? (
                                    <Spinner />
                                ) : (
                                    <HStack gap={2} wrap="wrap" mb={3}>
                                        <CSelect value={direccionId} onChange={(e) => setDireccionId(e.target.value)} maxW="xs">
                                            <option value="">— Seleccionar —</option>
                                            {direcciones.map((d: any) => (
                                                <option key={d.id} value={d.id}>
                                                    {d.etiqueta ?? d.calle ?? d.id}
                                                </option>
                                            ))}
                                        </CSelect>
                                        <Button variant="subtle" onClick={() => setDireccionId("")}>Limpiar</Button>
                                    </HStack>
                                )}

                                <Heading size="sm" mb={2}>…o crear dirección</Heading>
                                <HStack gap={2} wrap="wrap">
                                    <Input placeholder="Etiqueta (Casa, Oficina…)" value={nuevaDireccionEtiqueta} onChange={(e) => setNuevaDireccionEtiqueta(e.target.value)} maxW="sm" />
                                    <Input placeholder="Calle" value={nuevaCalle} onChange={(e) => setNuevaCalle(e.target.value)} maxW="sm" />
                                    <Input placeholder="Nº *" value={nuevoNumero} onChange={(e) => setNuevoNumero(e.target.value)} maxW="100px" />
                                    <Input placeholder="CP" value={nuevaCP} onChange={(e) => setNuevaCP(e.target.value)} maxW="100px" />
                                    <Input placeholder="Ciudad" value={nuevaCiudad} onChange={(e) => setNuevaCiudad(e.target.value)} maxW="xs" />
                                    <Input placeholder="Provincia" value={nuevaProvincia} onChange={(e) => setNuevaProvincia(e.target.value)} maxW="xs" />
                                    <Button onClick={() => crearDireccion.mutate()} disabled={!clienteId || !nuevoNumero}>Crear</Button>
                                </HStack>
                            </>
                        )}
                    </Box>
                </Tabs.Content>

                {/* Paso 4: Servicios */}
                <Tabs.Content value="servicios">
                    <Box borderWidth="1px" borderRadius="lg" p={4} bg="white">
                        <Heading size="sm" mb={2}>Añadir servicios</Heading>
                        <LineaPicker servicios={servicios as any[]} onAdd={addLinea} />

                        <Table.Root mt={3}>
                            <Table.Header>
                                <Table.Row>
                                    <Table.ColumnHeader>Servicio</Table.ColumnHeader>
                                    <Table.ColumnHeader>Detalles</Table.ColumnHeader>
                                    <Table.ColumnHeader textAlign="right">Cantidad</Table.ColumnHeader>
                                    <Table.ColumnHeader textAlign="right">Unitario</Table.ColumnHeader>
                                    <Table.ColumnHeader textAlign="right">Total</Table.ColumnHeader>
                                    <Table.ColumnHeader textAlign="right"></Table.ColumnHeader>
                                </Table.Row>
                            </Table.Header>
                            <Table.Body>
                                {lineas.map((l, idx) => {
                                    const s = (servicios as any[]).find((x) => String(x.id) === l.servicio_id)
                                    return (
                                        <Table.Row key={idx}>
                                            {/* Servicio: nombre + descripción de catálogo */}
                                            <Table.Cell>
                                                <VStack align="start" gap={0}>
                                                    <Text fontWeight="semibold" fontSize="sm">
                                                        {s?.nombre ?? l.servicio_id}
                                                    </Text>
                                                    {(s as any)?.descripcion && (
                                                        <Text fontSize="xs" color="gray.600">
                                                            {(s as any).descripcion}
                                                        </Text>
                                                    )}
                                                </VStack>
                                            </Table.Cell>

                                            <Table.Cell>{l.descripcion ?? "—"}</Table.Cell>
                                            <Table.Cell textAlign="right">{l.cantidad}</Table.Cell>
                                            <Table.Cell textAlign="right">{money(l.precio_unitario)}</Table.Cell>
                                            <Table.Cell textAlign="right">{money(l.total)}</Table.Cell>
                                            <Table.Cell textAlign="right">
                                                <Button size="xs" variant="subtle" colorPalette="red" onClick={() => removeLinea(idx)}>
                                                    Eliminar
                                                </Button>
                                            </Table.Cell>
                                        </Table.Row>
                                    )
                                })}
                            </Table.Body>

                        </Table.Root>
                    </Box>
                </Tabs.Content>

                {/* Paso 5: Agenda (con disponibilidad) */}
                <Tabs.Content value="agenda">
                    <Box borderWidth="1px" borderRadius="lg" p={4} bg="white">
                        <Heading size="sm" mb={1}>Agenda</Heading>
                        <Text color="fg.muted" mb={2}>
                            Selecciona zona, servicio base (para disponibilidad), fecha y hora.
                        </Text>

                        <VStack align="stretch" gap={4}>
                            <Field required label="Zona">
                                {loadingZonas ? (
                                    <Spinner />
                                ) : (
                                    <CSelect
                                        value={zonaId}
                                        onChange={(e) => setZonaId(e.target.value)}
                                        maxW="xs"
                                    >
                                        {zonaOptions.map((o) => (
                                            <option key={o.id} value={o.id}>
                                                {o.descripcion}
                                            </option>
                                        ))}
                                    </CSelect>
                                )}
                            </Field>

                            <Field required label="Servicio base (para disponibilidad)">
                                <CSelect
                                    value={servicioBaseId}
                                    onChange={(e) => setServicioBaseId(e.target.value)}
                                    maxW="xs"
                                    disabled={lineas.length === 0}
                                >
                                    {servicioBaseOptions.map((o) => (
                                        <option key={o.id} value={o.id}>
                                            {o.descripcion}
                                        </option>
                                    ))}
                                </CSelect>
                            </Field>

                            <HStack gap={3} wrap="wrap">
                                <Field required label="Fecha">
                                    <Input type="date" value={fecha} onChange={(e) => setFecha(e.target.value)} />
                                </Field>

                                <Field required label="Hora">
                                    {loadingHoras ? (
                                        <Spinner />
                                    ) : (
                                        <CSelect
                                            value={hora}
                                            onChange={(e) => setHora(e.target.value)}
                                            maxW="xs"
                                        >
                                            {horaOptions.map((o) => (
                                                <option key={o.id} value={o.id}>
                                                    {o.descripcion}
                                                </option>
                                            ))}
                                        </CSelect>
                                    )}
                                </Field>
                            </HStack>
                        </VStack>
                    </Box>
                </Tabs.Content>
            </Tabs.Root>

            <HStack mt={4} gap={3} justify="space-between" w="full">
                    <Button
                        variant="subtle"
                        onClick={() => navigate({ to: "/$dominio/planning/orders", params: { dominio: dominio! } })}
                    >
                        Cancelar
                    </Button>
                    <Button onClick={() => crearOrden.mutate()} disabled={!canCreate}>
                        Crear orden
                    </Button>
                </HStack>
        </Container>
    )
}

function LineaPicker({
    servicios,
    onAdd,
}: {
    servicios: any[]
    onAdd: (l: Linea) => void
}) {
    const [servicioId, setServicioId] = useState<string>("")
    const [cantidad, setCantidad] = useState<number>(1)
    const [descripcion, setDescripcion] = useState<string>("")
    const [precioUnitario, setPrecioUnitario] = useState<number>(0)

    const total = calcTotal(cantidad, precioUnitario)

    const reset = () => {
        setServicioId("")
        setCantidad(1)
        setDescripcion("")
        setPrecioUnitario(0)
    }

    return (
        <Flex w="full" gap={3} align="end" wrap="nowrap">
            {/* IZQUIERDA: Servicio + Detalles (bloque rojo) */}
            <HStack gap={2} flex="1" minW={0}>
                <CSelect
                    value={servicioId}
                    onChange={(e) => setServicioId(e.target.value)}
                    w="260px"             // ancho fijo para que no colapse
                    flexShrink={0}
                >
                    <option value="">— Seleccionar servicio —</option>
                    {(servicios ?? []).map((s: any) => (
                        <option key={s.id} value={s.id}>{s.nombre}</option>
                    ))}
                </CSelect>

                <Input
                    placeholder="Detalles (m², habitaciones, BTU, etc.)"
                    value={descripcion}
                    onChange={(e) => setDescripcion(e.target.value)}
                    flex="1"              // ocupa el resto del espacio del bloque rojo
                    minW={0}
                />
            </HStack>

            {/* DERECHA: Cantidad + Unitario (bloque azul) */}
            <HStack gap={2} flexShrink={0}>
                <Input
                    type="number"
                    min={1}
                    step={1}
                    value={cantidad}
                    onChange={(e) => setCantidad(Number(e.target.value))}
                    w="110px"
                    aria-label="Cantidad"
                />
                <Input
                    type="number"
                    min={0}
                    step="0.01"
                    value={Number.isFinite(precioUnitario) ? precioUnitario : 0}
                    onChange={(e) => setPrecioUnitario(parseFloat(e.target.value))}
                    w="140px"
                    aria-label="Precio unitario"
                    placeholder="Unitario"
                />
            </HStack>

            {/* Total + botón al extremo derecho */}
            <Text ml="auto" whiteSpace="nowrap">
                <b>Total:</b> {money(total)}
            </Text>
            <Button
                onClick={() => {
                    if (servicioId) {
                        onAdd({
                            servicio_id: servicioId,
                            cantidad,
                            descripcion,
                            precio_unitario: precioUnitario,
                            total,
                        })
                        // reset rápidos
                        setServicioId("")
                        setDescripcion("")
                        setCantidad(1)
                        setPrecioUnitario(0)
                    }
                }}
                disabled={!servicioId}
                flexShrink={0}
            >
                Añadir
            </Button>
        </Flex>
    )

}

export default OrderWizardPage
