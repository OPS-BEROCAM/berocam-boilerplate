// src/routes/$dominio/planning/settings.tsx
import { useEffect, useMemo, useState } from "react"
import { FormProvider, useForm } from "react-hook-form"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createRoute } from "@tanstack/react-router"
import { DominioLayoutRoute } from "../_layout"

import {
  Box,
  Button,
  Container,
  Flex,
  Heading,
  HStack,
  IconButton,
  Input,
  Spinner,
  Table,
  Text,
  VStack,
  Separator,
  Tabs,
} from "@chakra-ui/react"
import { FiEdit2, FiPlus, FiTrash2, FiInfo } from "react-icons/fi"

import {
  ServiciosService,
  TiposServicioRecursosService,
  ZonasGeograficasService,
  ServicioOut,
  TipoServicioRecursoRead,
  ZonaGeograficaRead,
} from "@/client"

import useCustomToast from "@/hooks/useCustomToast"
import { Field } from "@/components/ui/field"
import {
  DialogBody,
  DialogCloseTrigger,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogRoot,
  DialogTitle,
} from "@/components/ui/dialog"

// ---------- Helpers generales ----------
const apiToHHMM = (t?: string | null) => (t ? t.slice(0, 5) : "")
const hhmmToApi = (t: string) => (t?.length === 5 ? `${t}:00` : t || "")

// ---------- Modales ----------
type ServicioForm = {
  nombre: string
  descripcion?: string | null
  activo?: boolean | null
}

export const DominioPlanningSettingsRoute = createRoute({
  path: "/planning/settings",
  getParentRoute: () => DominioLayoutRoute,
  component: PlanningSettingsServicesPage,
})

// --- Modal de Zona ---
type ZonaForm = {
  nombre: string
  jornada_inicio: string // HH:mm
  jornada_fin: string    // HH:mm
}

function ZonaModal({
  isOpen,
  onClose,
  zona,
  onSaved,
}: {
  isOpen: boolean
  onClose: () => void
  zona?: ZonaGeograficaRead | null
  onSaved?: () => void
}) {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const methods = useForm<ZonaForm>({
    defaultValues: {
      nombre: zona?.nombre ?? "",
      jornada_inicio: apiToHHMM(zona?.jornada_inicio) || "08:00",
      jornada_fin: apiToHHMM(zona?.jornada_fin) || "18:00",
    },
    mode: "onBlur",
  })
  const { register, handleSubmit, reset, formState: { isSubmitting } } = methods

  useEffect(() => {
    reset({
      nombre: zona?.nombre ?? "",
      jornada_inicio: apiToHHMM(zona?.jornada_inicio) || "08:00",
      jornada_fin: apiToHHMM(zona?.jornada_fin) || "18:00",
    })
  }, [zona, reset])

  const createMutation = useMutation({
    mutationFn: (data: ZonaForm) =>
      ZonasGeograficasService.zonasGeograficasCrearZona({
        nombre: data.nombre,
        jornada_inicio: hhmmToApi(data.jornada_inicio),
        jornada_fin: hhmmToApi(data.jornada_fin),
      }),
    onSuccess: () => {
      showSuccessToast("Zona creada")
      qc.invalidateQueries({ queryKey: ["zonas"] })
      onSaved?.()
      onClose()
    },
    onError: () => showErrorToast("No se pudo crear la zona"),
  })

  const updateMutation = useMutation({
    mutationFn: (data: ZonaForm) =>
      ZonasGeograficasService.zonasGeograficasActualizarZona(zona!.id, {
        nombre: data.nombre,
        jornada_inicio: hhmmToApi(data.jornada_inicio),
        jornada_fin: hhmmToApi(data.jornada_fin),
      }),
    onSuccess: () => {
      showSuccessToast("Zona actualizada")
      qc.invalidateQueries({ queryKey: ["zonas"] })
      onSaved?.()
      onClose()
    },
    onError: () => showErrorToast("No se pudo actualizar la zona"),
  })

  const onSubmit = (values: ZonaForm) => {
    if (values.jornada_inicio >= values.jornada_fin) {
      showErrorToast("La hora de inicio debe ser menor que la hora de fin")
      return
    }
    if (zona?.id) return updateMutation.mutate(values)
    return createMutation.mutate(values)
  }

  return (
    <DialogRoot open={isOpen} onOpenChange={({ open }) => !open && onClose()}>
      <DialogContent>
        <FormProvider {...methods}>
          <form onSubmit={handleSubmit(onSubmit)}>
            <DialogHeader>
              <DialogTitle>{zona ? "Editar zona" : "Nueva zona"}</DialogTitle>
            </DialogHeader>
            <DialogBody>
              <VStack gap={4} align="stretch">
                <Field label="Nombre" required>
                  <Input {...register("nombre", { required: "Requerido" })} />
                </Field>
                <HStack>
                  <Field label="Inicio de jornada" required>
                    <Input type="time" step={60} {...register("jornada_inicio", { required: true })} />
                  </Field>
                  <Field label="Fin de jornada" required>
                    <Input type="time" step={60} {...register("jornada_fin", { required: true })} />
                  </Field>
                </HStack>
              </VStack>
            </DialogBody>
            <DialogFooter gap={2}>
              <Button variant="ghost" onClick={onClose} type="button">Cancelar</Button>
              <Button type="submit" loading={isSubmitting}>
                {zona ? "Guardar" : "Crear"}
              </Button>
            </DialogFooter>
          </form>
        </FormProvider>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

// --- Modal de Servicio ---
function ServicioModal({
  isOpen,
  onClose,
  servicio,
  onSaved,
}: {
  isOpen: boolean
  onClose: () => void
  servicio?: ServicioOut | null
  onSaved?: () => void
}) {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const methods = useForm<ServicioForm>({
    defaultValues: {
      nombre: servicio?.nombre ?? "",
      descripcion: (servicio as any)?.descripcion ?? "",
      activo: (servicio as any)?.activo ?? true,
    },
    mode: "onBlur",
  })
  const { register, handleSubmit, reset, formState: { isSubmitting } } = methods

  useEffect(() => {
    reset({
      nombre: servicio?.nombre ?? "",
      descripcion: (servicio as any)?.descripcion ?? "",
      activo: (servicio as any)?.activo ?? true,
    })
  }, [servicio, reset])

  const createMutation = useMutation({
    mutationFn: (data: ServicioForm) =>
      ServiciosService.serviciosCrearServicio({
        nombre: data.nombre,
        descripcion: (data.descripcion ?? "") as any,
        activo: (data.activo ?? true) as any,
      }),
    onSuccess: () => {
      showSuccessToast("Servicio creado")
      qc.invalidateQueries({ queryKey: ["servicios"] })
      onSaved?.()
      onClose()
    },
    onError: () => showErrorToast("No se pudo crear el servicio"),
  })

  const onSubmit = (values: ServicioForm) => {
    if (servicio?.id) {
      showErrorToast("Falta endpoint de actualización en el backend")
      return
    }
    createMutation.mutate(values)
  }

  return (
    <DialogRoot open={isOpen} onOpenChange={({ open }) => !open && onClose()}>
      <DialogContent>
        <FormProvider {...methods}>
          <form onSubmit={handleSubmit(onSubmit)}>
            <DialogHeader>
              <DialogTitle>{servicio ? "Editar servicio" : "Nuevo servicio"}</DialogTitle>
            </DialogHeader>
            <DialogBody>
              <VStack gap={4} align="stretch">
                <Field label="Nombre" required>
                  <Input {...register("nombre", { required: "Requerido" })} />
                </Field>
                <Field label="Descripción">
                  <Input {...register("descripcion")} />
                </Field>
              </VStack>
            </DialogBody>
            <DialogFooter gap={2}>
              <Button variant="ghost" onClick={onClose} type="button">Cancelar</Button>
              <Button type="submit" loading={isSubmitting}>
                {servicio ? "Guardar" : "Crear"}
              </Button>
            </DialogFooter>
          </form>
        </FormProvider>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

type ReqForm = {
  tipo_recurso: string
  cantidad: number
  duracion: number
  buffer: number
}

function RequerimientoModal({
  isOpen,
  onClose,
  tipoServicioId,
  req,
  onSaved,
}: {
  isOpen: boolean
  onClose: () => void
  tipoServicioId: string
  req?: TipoServicioRecursoRead | null
  onSaved?: () => void
}) {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const methods = useForm<ReqForm>({
    defaultValues: {
      tipo_recurso: req?.tipo_recurso ?? "",
      cantidad: req?.cantidad ?? 1,
      duracion: req?.duracion ?? 60,
      buffer: req?.buffer ?? 15,
    },
    mode: "onBlur",
  })
  const { register, handleSubmit, reset, formState: { isSubmitting } } = methods

  useEffect(() => {
    reset({
      tipo_recurso: req?.tipo_recurso ?? "",
      cantidad: req?.cantidad ?? 1,
      duracion: req?.duracion ?? 60,
      buffer: req?.buffer ?? 15,
    })
  }, [req, reset])

  const createMutation = useMutation({
    mutationFn: (data: ReqForm) =>
      TiposServicioRecursosService.tiposServicioRecursosCrearRequerimiento({
        tipo_servicio_id: tipoServicioId as any,
        tipo_recurso: data.tipo_recurso,
        cantidad: Number(data.cantidad),
        duracion: Number(data.duracion),
        buffer: Number(data.buffer),
      }),
    onSuccess: () => {
      showSuccessToast("Requerimiento creado")
      qc.invalidateQueries({ queryKey: ["requerimientos", tipoServicioId] })
      onSaved?.()
      onClose()
    },
    onError: () => showErrorToast("No se pudo crear el requerimiento"),
  })

  const updateMutation = useMutation({
    mutationFn: (data: ReqForm) =>
      TiposServicioRecursosService.tiposServicioRecursosActualizarRequerimiento(
        req!.id,
        {
          tipo_servicio_id: tipoServicioId as any,
          tipo_recurso: data.tipo_recurso,
          cantidad: Number(data.cantidad),
          duracion: Number(data.duracion),
          buffer: Number(data.buffer),
        }
      ),
    onSuccess: () => {
      showSuccessToast("Requerimiento actualizado")
      qc.invalidateQueries({ queryKey: ["requerimientos", tipoServicioId] })
      onSaved?.()
      onClose()
    },
    onError: () => showErrorToast("No se pudo actualizar el requerimiento"),
  })

  const onSubmit = (values: ReqForm) => {
    if (req?.id) return updateMutation.mutate(values)
    return createMutation.mutate(values)
  }

  return (
    <DialogRoot open={isOpen} onOpenChange={({ open }) => !open && onClose()}>
      <DialogContent>
        <FormProvider {...methods}>
          <form onSubmit={handleSubmit(onSubmit)}>
            <DialogHeader>
              <DialogTitle>{req ? "Editar requerimiento" : "Nuevo requerimiento"}</DialogTitle>
            </DialogHeader>
            <DialogBody>
              <VStack gap={4} align="stretch">
                <Field label="Tipo de recurso" required>
                  <Input placeholder="técnico / vehículo / equipo..." {...register("tipo_recurso", { required: "Requerido" })} />
                </Field>
                <HStack>
                  <Field label="Cantidad" required>
                    <Input type="number" min={1} step={1} {...register("cantidad", { valueAsNumber: true, min: 1 })} />
                  </Field>
                  <Field label="Duración (min)" required>
                    <Input type="number" min={15} step={5} {...register("duracion", { valueAsNumber: true, min: 1 })} />
                  </Field>
                  <Field label="Buffer (min)" required>
                    <Input type="number" min={0} step={5} {...register("buffer", { valueAsNumber: true, min: 0 })} />
                  </Field>
                </HStack>
              </VStack>
            </DialogBody>
            <DialogFooter gap={2}>
              <Button variant="ghost" onClick={onClose} type="button">Cancelar</Button>
              <Button type="submit" loading={isSubmitting}>
                {req ? "Guardar" : "Crear"}
              </Button>
            </DialogFooter>
          </form>
        </FormProvider>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

// ---------- Helpers "panel" ----------
function Panel({
  title,
  right,
  children,
}: {
  title: string | React.ReactNode
  right?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden" flex="1 1 0">
      <Box px={4} py={3} borderBottomWidth="1px">
        <HStack justify="space-between">
          {typeof title === "string" ? <Heading size="md">{title}</Heading> : title}
          {right}
        </HStack>
      </Box>
      <Box p={4}>{children}</Box>
    </Box>
  )
}

// ---------- Página ----------
export default function PlanningSettingsServicesPage() {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  // ZONAS
  const { data: zonas, isLoading: loadingZonas } = useQuery({
    queryKey: ["zonas"],
    queryFn: () => ZonasGeograficasService.zonasGeograficasListarZonas(),
    staleTime: 5 * 60_000,
  })

  const [zonaSel, setZonaSel] = useState<ZonaGeograficaRead | null>(null)
  const [openZonaModal, setOpenZonaModal] = useState(false)

  const deleteZona = useMutation({
    mutationFn: (id: string) => ZonasGeograficasService.zonasGeograficasEliminarZona(id),
    onSuccess: () => {
      showSuccessToast("Zona eliminada")
      qc.invalidateQueries({ queryKey: ["zonas"] })
    },
    onError: () => showErrorToast("No se pudo eliminar la zona"),
  })

  // SERVICIOS
  const { data: servicios, isLoading: loadingServicios } = useQuery({
    queryKey: ["servicios"],
    queryFn: () => ServiciosService.serviciosListarServicios(),
    staleTime: 5 * 60_000,
  })

  const [servicioSel, setServicioSel] = useState<ServicioOut | null>(null)
  const [openServicioModal, setOpenServicioModal] = useState(false)
  const [openReqModal, setOpenReqModal] = useState(false)
  const [reqSel, setReqSel] = useState<TipoServicioRecursoRead | null>(null)

  // Requerimientos del servicio seleccionado
  const { data: requerimientos, isLoading: loadingReqs } = useQuery({
    queryKey: ["requerimientos", servicioSel?.id],
    queryFn: async () => {
      if (!servicioSel?.id) return []
      return TiposServicioRecursosService.tiposServicioRecursosListarRequerimientos(
        servicioSel.id
      )
    },
    enabled: !!servicioSel?.id,
  })

  const deleteReq = useMutation({
    mutationFn: (id: string) =>
      TiposServicioRecursosService.tiposServicioRecursosEliminarRequerimiento(id),
    onSuccess: () => {
      showSuccessToast("Requerimiento eliminado")
      qc.invalidateQueries({ queryKey: ["requerimientos", servicioSel?.id] })
    },
    onError: () => showErrorToast("No se pudo eliminar el requerimiento"),
  })

  const totalMin = useMemo(() => {
    if (!requerimientos || requerimientos.length === 0) return 0
    return Math.max(...requerimientos.map(r => r.duracion + r.buffer))
  }, [requerimientos])

  return (
    <Container maxW="full">
      <Heading size="lg" textAlign={{ base: "center", md: "left" }} py={12}>
        Configuración · Jornada por zona, Tipos de servicio & Requerimientos
      </Heading>

      <Tabs.Root defaultValue="zonas" variant="subtle">
        <Tabs.List>
          <Tabs.Trigger value="zonas">Jornada por zona</Tabs.Trigger>
          <Tabs.Trigger value="servicios">Tipos de servicios y requerimientos</Tabs.Trigger>
        </Tabs.List>

        {/* --- TAB 1: ZONAS --- */}
        <Tabs.Content value="zonas">
          <Panel
            title="Zonas geográficas & jornada"
            right={
              <Button onClick={() => { setZonaSel(null); setOpenZonaModal(true) }}>
                <HStack gap={2}><FiPlus /><span>Nueva zona</span></HStack>
              </Button>
            }
          >
            {loadingZonas ? (
              <Flex justify="center" py={8}><Spinner /></Flex>
            ) : (
              <>
                <Table.Root>
                  <Table.Header>
                    <Table.Row>
                      <Table.ColumnHeader>Nombre</Table.ColumnHeader>
                      <Table.ColumnHeader textAlign="right">Jornada</Table.ColumnHeader>
                      <Table.ColumnHeader />
                    </Table.Row>
                  </Table.Header>
                  <Table.Body>
                    {(zonas ?? []).map((z) => (
                      <Table.Row
                        key={z.id}
                        _hover={{ bg: "gray.50", cursor: "pointer" }}
                        onClick={() => setZonaSel(z)}
                      >
                        <Table.Cell>
                          <Text fontWeight="semibold">{z.nombre}</Text>
                        </Table.Cell>
                        <Table.Cell textAlign="right">
                          {apiToHHMM(z.jornada_inicio)} — {apiToHHMM(z.jornada_fin)}
                        </Table.Cell>
                        <Table.Cell>
                          <HStack justify="end" gap={2}>
                            <IconButton
                              aria-label="Editar"
                              size="xs"
                              variant="ghost"
                              onClick={(e) => { e.stopPropagation(); setZonaSel(z); setOpenZonaModal(true) }}
                            >
                              <FiEdit2 />
                            </IconButton>
                            <IconButton
                              aria-label="Eliminar"
                              size="xs"
                              variant="ghost"
                              onClick={(e) => { e.stopPropagation(); deleteZona.mutate(z.id) }}
                            >
                              <FiTrash2 />
                            </IconButton>
                          </HStack>
                        </Table.Cell>
                      </Table.Row>
                    ))}
                  </Table.Body>
                </Table.Root>

                {(zonas ?? []).length === 0 && (
                  <Text color="gray.600" mt={3}>
                    No hay zonas aún. Crea la primera para definir su jornada.
                  </Text>
                )}
              </>
            )}
          </Panel>
        </Tabs.Content>

        {/* --- TAB 2: SERVICIOS & REQS --- */}
        <Tabs.Content value="servicios">
          <Flex gap={6} direction={{ base: "column", lg: "row" }}>
            {/* === Panel TIPOS DE SERVICIO === */}
            <Panel
              title="Tipos de servicio"
              right={
                <Button onClick={() => { setServicioSel(null); setOpenServicioModal(true) }}>
                  <HStack gap={2}><FiPlus /><span>Nuevo</span></HStack>
                </Button>
              }
            >
              {loadingServicios ? (
                <Flex justify="center" py={8}><Spinner /></Flex>
              ) : (
                <VStack align="stretch" gap={2}>
                  {(servicios ?? []).map((s) => (
                    <Box
                      key={s.id}
                      px={3}
                      py={2}
                      borderRadius="lg"
                      bg={servicioSel?.id === s.id ? "gray.100" : "transparent"}
                      _hover={{ bg: "gray.50", cursor: "pointer" }}
                      onClick={() => setServicioSel(s)}
                    >
                      <HStack justify="space-between">
                        <VStack align="start" gap={0}>
                          <Text fontWeight="semibold">{s.nombre}</Text>
                          {(s as any)?.descripcion && (
                            <Text fontSize="sm" color="gray.600">
                              {(s as any).descripcion}
                            </Text>
                          )}
                        </VStack>
                        <HStack>
                          <span title="Tu OpenAPI no incluye PUT/DELETE para servicios">
                            <IconButton
                              aria-label="Editar"
                              size="xs"
                              onClick={(e) => { e.stopPropagation(); setServicioSel(s); setOpenServicioModal(true) }}
                              disabled
                              variant="ghost"
                            >
                              <FiEdit2 />
                            </IconButton>
                          </span>
                          <span title="Tu OpenAPI no incluye DELETE /servicios/{id}">
                            <IconButton
                              aria-label="Eliminar"
                              size="xs"
                              disabled
                              variant="ghost"
                            >
                              <FiTrash2 />
                            </IconButton>
                          </span>
                        </HStack>
                      </HStack>
                    </Box>
                  ))}
                  {(servicios ?? []).length === 0 && (
                    <Text color="gray.600">No hay servicios aún. Crea el primero.</Text>
                  )}
                </VStack>
              )}
            </Panel>

            {/* === Panel REQUERIMIENTOS === */}
            <Panel
              title={
                <HStack>
                  <Heading size="md">
                    Requerimientos {servicioSel ? `· ${servicioSel.nombre}` : ""}
                  </Heading>
                  {!servicioSel && (
                    <span title="Selecciona un servicio para ver/editar sus requerimientos">
                      <FiInfo />
                    </span>
                  )}
                </HStack>
              }
              right={
                <Button
                  onClick={() => servicioSel && (setReqSel(null), setOpenReqModal(true))}
                  disabled={!servicioSel}
                >
                  <HStack gap={2}><FiPlus /><span>Añadir requerimiento</span></HStack>
                </Button>
              }
            >
              {!servicioSel ? (
                <Text color="gray.600">Selecciona un servicio.</Text>
              ) : loadingReqs ? (
                <Flex justify="center" py={8}><Spinner /></Flex>
              ) : (
                <>
                  <Table.Root>
                    <Table.Header>
                      <Table.Row>
                        <Table.ColumnHeader>Tipo recurso</Table.ColumnHeader>
                        <Table.ColumnHeader textAlign="right">Cantidad</Table.ColumnHeader>
                        <Table.ColumnHeader textAlign="right">Duración (min)</Table.ColumnHeader>
                        <Table.ColumnHeader textAlign="right">Buffer (min)</Table.ColumnHeader>
                        <Table.ColumnHeader />
                      </Table.Row>
                    </Table.Header>
                    <Table.Body>
                      {(requerimientos ?? []).map((r) => (
                        <Table.Row key={r.id}>
                          <Table.Cell>{r.tipo_recurso}</Table.Cell>
                          <Table.Cell textAlign="right">{r.cantidad}</Table.Cell>
                          <Table.Cell textAlign="right">{r.duracion}</Table.Cell>
                          <Table.Cell textAlign="right">{r.buffer}</Table.Cell>
                          <Table.Cell>
                            <HStack justify="end" gap={2}>
                              <IconButton
                                aria-label="Editar"
                                size="xs"
                                variant="ghost"
                                onClick={() => { setReqSel(r); setOpenReqModal(true) }}
                              >
                                <FiEdit2 />
                              </IconButton>
                              <IconButton
                                aria-label="Eliminar"
                                size="xs"
                                variant="ghost"
                                onClick={() => deleteReq.mutate(r.id)}
                              >
                                <FiTrash2 />
                              </IconButton>
                            </HStack>
                          </Table.Cell>
                        </Table.Row>
                      ))}
                    </Table.Body>
                  </Table.Root>

                  <Separator my={4} />
                  <Text fontSize="sm" color="gray.600">
                    <b>Duración total estimada:</b> {totalMin} min (máximo entre todos los requerimientos).
                  </Text>
                </>
              )}
            </Panel>
          </Flex>
        </Tabs.Content>
      </Tabs.Root>

      {/* Modales */}
      <ServicioModal
        isOpen={openServicioModal}
        onClose={() => setOpenServicioModal(false)}
        servicio={servicioSel}
        onSaved={() => {}}
      />

      <ZonaModal
        isOpen={openZonaModal}
        onClose={() => setOpenZonaModal(false)}
        zona={zonaSel}
        onSaved={() => {}}
      />

      {servicioSel && (
        <RequerimientoModal
          isOpen={openReqModal}
          onClose={() => setOpenReqModal(false)}
          tipoServicioId={servicioSel.id}
          req={reqSel}
          onSaved={() => {}}
        />
      )}
    </Container>
  )
}
