// src/routes/$dominio/accesos.tsx
import React from "react"
import { createRoute } from "@tanstack/react-router"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
    Box,
    Button,
    Heading,
    HStack,
    VStack,
    Input,
    NativeSelect,
    Switch,
    Table,
    Text,
    Spinner,
    Dialog,
} from "@chakra-ui/react"
import QRCode from "react-qr-code"
import { DominioLayoutRoute } from "./_layout"
import {
    AccesosService,
    EdificiosService,
    DireccionClienteService,
    type AccesoCreate,
    type AccesoRead,
    type EdificioRead,
    EstadoAcceso,
    type DireccionClienteRead,
} from "@/client"
import useCustomToast from "@/hooks/useCustomToast"

export const DominioAccesosRoute = createRoute({
    path: "/accesos",
    getParentRoute: () => DominioLayoutRoute,
    component: AccesosPage,
})

// ===== formato completo de dirección (igual que en órdenes) =====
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

function AccesosPage() {
    const toast = useCustomToast()
    const qc = useQueryClient()

    const [filters, setFilters] = React.useState({
        desde: "",
        hasta: "",
        edificio_id: "",
        estado: "",
        q: "",
    })

    const [form, setForm] = React.useState<AccesoCreate>({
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
    })

    const [ultimoAcceso, setUltimoAcceso] = React.useState<AccesoRead | null>(null)
    const [isFormOpen, setIsFormOpen] = React.useState(false)

    const { data: edificios, isLoading: loadingEdificios } = useQuery({
        queryKey: ["edificios"],
        queryFn: () => EdificiosService.edificiosListarEdificios(),
    })

    const { data: direcciones, isLoading: loadingDirecciones } = useQuery({
        queryKey: ["direcciones"],
        queryFn: () => DireccionClienteService.direccionClienteListarDirecciones(),
    })

    const accesosQuery = useQuery({
        queryKey: ["accesos", filters],
        queryFn: () =>
            AccesosService.accesosBuscarAccesos(
                filters.desde || undefined,
                filters.hasta || undefined,
                filters.edificio_id || undefined,
                (filters.estado || undefined) as EstadoAcceso | undefined,
                filters.q || undefined
            ),
    })

    const onChangeForm = (field: keyof AccesoCreate, value: any) => {
        setForm((f) => ({ ...f, [field]: value }))
    }

    const crearMutation = useMutation({
        mutationFn: (payload: AccesoCreate) => AccesosService.accesosCrearAcceso(payload),
        onSuccess: (data) => {
            setUltimoAcceso(data)
            toast.showSuccessToast("Acceso creado correctamente")
            qc.invalidateQueries({ queryKey: ["accesos"] })
            setIsFormOpen(false)
        },
        onError: () => toast.showErrorToast("No se ha podido crear el acceso"),
    })

    const onSubmit = (e: React.FormEvent) => {
        e.preventDefault()
        if (
            !form.edificio_id ||
            !form.direccion_id ||
            !form.nombre_completo ||
            !form.fecha_hora_entrada ||
            !form.fecha_hora_salida
        ) {
            toast.showErrorToast("Faltan datos obligatorios")
            return
        }
        crearMutation.mutate(form)
    }

    return (
        <Box p={4}>
            <HStack justify="space-between" mb={4}>
                <Heading size="lg">Gestión de accesos</Heading>
                <Button colorPalette="blue" onClick={() => setIsFormOpen(true)}>
                    Nueva solicitud de acceso
                </Button>
            </HStack>

            {/* Búsqueda + listado (pantalla principal) */}
            <Box>
                <Heading size="md" mb={3}>
                    Accesos gestionados
                </Heading>

                <VStack align="stretch" gap={3} mb={3}>
                    <HStack>
                        <Box flex="1">
                            <Text mb={1} fontWeight="medium">
                                Desde
                            </Text>
                            <Input
                                type="datetime-local"
                                value={filters.desde}
                                onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                                    setFilters((f) => ({ ...f, desde: e.target.value }))
                                }
                            />
                        </Box>
                        <Box flex="1">
                            <Text mb={1} fontWeight="medium">
                                Hasta
                            </Text>
                            <Input
                                type="datetime-local"
                                value={filters.hasta}
                                onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                                    setFilters((f) => ({ ...f, hasta: e.target.value }))
                                }
                            />
                        </Box>
                    </HStack>

                    <HStack>
                        <Box flex="1">
                            <Text mb={1} fontWeight="medium">
                                Edificio
                            </Text>
                            <NativeSelect.Root>
                                <NativeSelect.Field
                                    value={filters.edificio_id}
                                    onChange={(e: React.ChangeEvent<HTMLSelectElement>) =>
                                        setFilters((f) => ({ ...f, edificio_id: e.target.value }))
                                    }
                                >
                                    <option value="">Todos</option>
                                    {(edificios ?? []).map((e: EdificioRead) => (
                                        <option key={e.id} value={e.id}>
                                            {e.nombre}
                                        </option>
                                    ))}
                                </NativeSelect.Field>
                                <NativeSelect.Indicator />
                            </NativeSelect.Root>
                        </Box>

                        <Box flex="1">
                            <Text mb={1} fontWeight="medium">
                                Estado
                            </Text>
                            <NativeSelect.Root>
                                <NativeSelect.Field
                                    value={filters.estado}
                                    onChange={(e: React.ChangeEvent<HTMLSelectElement>) =>
                                        setFilters((f) => ({ ...f, estado: e.target.value }))
                                    }
                                >
                                    <option value="">Todos</option>
                                    {Object.values(EstadoAcceso).map((est) => (
                                        <option key={est} value={est}>
                                            {est}
                                        </option>
                                    ))}
                                </NativeSelect.Field>
                                <NativeSelect.Indicator />
                            </NativeSelect.Root>
                        </Box>
                    </HStack>

                    <Box>
                        <Text mb={1} fontWeight="medium">
                            Búsqueda
                        </Text>
                        <Input
                            placeholder="Nombre, email, documento, matrícula..."
                            value={filters.q}
                            onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                                setFilters((f) => ({ ...f, q: e.target.value }))
                            }
                        />
                    </Box>
                </VStack>

                {accesosQuery.isLoading ? (
                    <Spinner />
                ) : (
                    <Table.Root size="sm">
                        <Table.Header>
                            <Table.Row>
                                <Table.ColumnHeader>Nombre</Table.ColumnHeader>
                                <Table.ColumnHeader>Edificio</Table.ColumnHeader>
                                <Table.ColumnHeader>Entrada</Table.ColumnHeader>
                                <Table.ColumnHeader>Salida</Table.ColumnHeader>
                                <Table.ColumnHeader>Estado</Table.ColumnHeader>
                            </Table.Row>
                        </Table.Header>
                        <Table.Body>
                            {(accesosQuery.data ?? []).map((a: AccesoRead) => (
                                <Table.Row key={a.id}>
                                    <Table.Cell>{a.nombre_completo}</Table.Cell>
                                    <Table.Cell>{a.edificio_id}</Table.Cell>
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
                                    <Table.Cell>{a.estado}</Table.Cell>
                                </Table.Row>
                            ))}
                        </Table.Body>
                    </Table.Root>
                )}

                {ultimoAcceso && ultimoAcceso.qr_value && (
                    <Box mt={6}>
                        <Heading size="sm" mb={2}>
                            Último acceso creado – QR
                        </Heading>
                        <Box p={4} borderWidth="1px" borderRadius="md" display="inline-block">
                            <QRCode value={ultimoAcceso.qr_value} size={192} />
                        </Box>
                        {ultimoAcceso.qr_url_operador && (
                            <Text mt={2} fontSize="sm">
                                URL del QR para compartir:{" "}
                                <a href={ultimoAcceso.qr_url_operador} target="_blank" rel="noreferrer">
                                    {ultimoAcceso.qr_url_operador}
                                </a>
                            </Text>
                        )}
                    </Box>
                )}
            </Box>

            {/* Modal de nueva solicitud de acceso */}
            <Dialog.Root
                open={isFormOpen}
                onOpenChange={(details: any) => setIsFormOpen(details.open)}
                size="lg"
                scrollBehavior="inside"
            >
                <Dialog.Backdrop />
                <Dialog.Positioner>
                    <Dialog.Content maxH="80vh" display="flex" flexDirection="column" my={8} bg="white"  >
                        <Dialog.CloseTrigger />
                        {/* Form completo dentro del contenido del diálogo */}
                        <Box as="form" onSubmit={onSubmit} display="flex"
                            flexDirection="column"
                            h="100%">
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
                                            <NativeSelect.Root>
                                                <NativeSelect.Field
                                                    value={form.edificio_id}
                                                    onChange={(e: React.ChangeEvent<HTMLSelectElement>) =>
                                                        onChangeForm("edificio_id", e.target.value)
                                                    }
                                                >
                                                    <option value="">Selecciona edificio</option>
                                                    {(edificios ?? []).map((e: EdificioRead) => (
                                                        <option key={e.id} value={e.id}>
                                                            {e.nombre}
                                                        </option>
                                                    ))}
                                                </NativeSelect.Field>
                                                <NativeSelect.Indicator />
                                            </NativeSelect.Root>
                                        )}
                                    </Box>

                                    <Box>
                                        <Text mb={1} fontWeight="medium">
                                            Dirección *
                                        </Text>
                                        {loadingDirecciones ? (
                                            <Spinner size="sm" />
                                        ) : (
                                            <NativeSelect.Root>
                                                <NativeSelect.Field
                                                    value={form.direccion_id ?? ""}
                                                    onChange={(e: React.ChangeEvent<HTMLSelectElement>) =>
                                                        onChangeForm("direccion_id", e.target.value || "")
                                                    }
                                                >
                                                    <option value="">Selecciona dirección</option>
                                                    {(direcciones ?? []).map((d: DireccionClienteRead) => (
                                                        <option key={d.id} value={d.id}>
                                                            {formatDireccion(d)}
                                                        </option>
                                                    ))}
                                                </NativeSelect.Field>
                                                <NativeSelect.Indicator />
                                            </NativeSelect.Root>
                                        )}
                                    </Box>

                                    <Box>
                                        <Text mb={1} fontWeight="medium">
                                            Nombre completo autorizado *
                                        </Text>
                                        <Input
                                            value={form.nombre_completo}
                                            onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                                                onChangeForm("nombre_completo", e.target.value)
                                            }
                                        />
                                    </Box>

                                    <HStack>
                                        <Box flex="1">
                                            <Text mb={1} fontWeight="medium">
                                                Email autorizado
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
                                            <Text mb={1} fontWeight="medium">
                                                Teléfono autorizado
                                            </Text>
                                            <Input
                                                value={form.telefono ?? ""}
                                                onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                                                    onChangeForm("telefono", e.target.value)
                                                }
                                            />
                                        </Box>
                                    </HStack>

                                    <Box>
                                        <Text mb={1} fontWeight="medium">
                                            Nº documento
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
                                                Fecha/hora entrada *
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
                                                Fecha/hora salida *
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

                                    <HStack>
                                        <Box flex="1">
                                            <Text mb={1} fontWeight="medium">
                                                Margen entrada (min)
                                            </Text>
                                            <Input
                                                type="number"
                                                value={form.margen_entrada ?? 0}
                                                onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                                                    onChangeForm("margen_entrada", Number(e.target.value) || 0)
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
                                                onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                                                    onChangeForm("margen_salida", Number(e.target.value) || 0)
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
                                                onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                                                    onChangeForm("num_acompanantes", Number(e.target.value) || 0)
                                                }
                                            />
                                        </Box>
                                        <Box flex="1">
                                            <Text mb={1} fontWeight="medium">
                                                Matrícula vehículo
                                            </Text>
                                            <Input
                                                value={form.matricula_vehiculo ?? ""}
                                                onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                                                    onChangeForm("matricula_vehiculo", e.target.value)
                                                }
                                            />
                                        </Box>
                                    </HStack>

                                    <Box>
                                        <Switch.Root
                                            checked={form.enviar_autorizado ?? false}
                                            onCheckedChange={(details: any) =>
                                                onChangeForm("enviar_autorizado", details.checked === true)
                                            }
                                        >
                                            <Switch.HiddenInput />
                                            <Switch.Control>
                                                <Switch.Thumb />
                                            </Switch.Control>
                                            <Switch.Label>Enviar directamente al autorizado</Switch.Label>
                                        </Switch.Root>
                                    </Box>
                                </VStack>
                            </Dialog.Body>

                            <Dialog.Footer justifyContent="flex-end" bg="white" gap={2}>
                                <Button
                                    type="button"
                                    variant="ghost"
                                    onClick={() => setIsFormOpen(false)}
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
        </Box>
    )
}

export default AccesosPage
