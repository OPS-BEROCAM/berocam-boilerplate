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
import { Checkbox } from "@/components/ui/checkbox"
import { FiEdit2, FiPlus, FiTrash2, FiInfo, FiCalendar } from "react-icons/fi"

import {
  ServiciosService,
  TiposServicioRecursosService,
  ZonasGeograficasService,
  ServicioOut,
  TipoServicioRecursoRead,
  ZonaGeograficaRead,
  OpenAPI,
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
const pad2 = (n?: number | null) => (n == null ? "" : String(n).padStart(2, "0"))

// ---------- Tipos locales Festivos ----------
type Festivo = {
  id: string
  zona_id: string | null
  // opción A
  fecha?: string | null // YYYY-MM-DD
  // opción B
  recurrente?: boolean
  dia?: number | null
  mes?: number | null
  // extras
  descripcion?: string | null
  activo?: boolean | null
}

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
  jornada_fin: string // HH:mm
  sabado_habil?: boolean
  sabado_inicio?: string // HH:mm
  sabado_fin?: string // HH:mm
  domingo_habil?: boolean
  domingo_inicio?: string // HH:mm
  domingo_fin?: string // HH:mm
  festivo_habil?: boolean
  festivo_inicio?: string // HH:mm
  festivo_fin?: string // HH:mm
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
      sabado_habil: (zona as any)?.sabado_habil ?? false,
      sabado_inicio: apiToHHMM((zona as any)?.sabado_inicio) || "",
      sabado_fin: apiToHHMM((zona as any)?.sabado_fin) || "",
      domingo_habil: (zona as any)?.domingo_habil ?? false,
      domingo_inicio: apiToHHMM((zona as any)?.domingo_inicio) || "",
      domingo_fin: apiToHHMM((zona as any)?.domingo_fin) || "",
      festivo_habil: (zona as any)?.festivo_habil ?? false,
      festivo_inicio: apiToHHMM((zona as any)?.festivo_inicio) || "",
      festivo_fin: apiToHHMM((zona as any)?.festivo_fin) || "",
    },
    mode: "onBlur",
  })
  const { register, handleSubmit, reset, formState: { isSubmitting } } = methods

  useEffect(() => {
    reset({
      nombre: zona?.nombre ?? "",
      jornada_inicio: apiToHHMM(zona?.jornada_inicio) || "08:00",
      jornada_fin: apiToHHMM(zona?.jornada_fin) || "18:00",
      sabado_habil: (zona as any)?.sabado_habil ?? false,
      sabado_inicio: apiToHHMM((zona as any)?.sabado_inicio) || "",
      sabado_fin: apiToHHMM((zona as any)?.sabado_fin) || "",
      domingo_habil: (zona as any)?.domingo_habil ?? false,
      domingo_inicio: apiToHHMM((zona as any)?.domingo_inicio) || "",
      domingo_fin: apiToHHMM((zona as any)?.domingo_fin) || "",
      festivo_habil: (zona as any)?.festivo_habil ?? false,
      festivo_inicio: apiToHHMM((zona as any)?.festivo_inicio) || "",
      festivo_fin: apiToHHMM((zona as any)?.festivo_fin) || "",
    })
  }, [zona, reset])

  const createMutation = useMutation({
    mutationFn: (data: ZonaForm) =>
      ZonasGeograficasService.zonasGeograficasCrearZona({
        nombre: data.nombre,
        jornada_inicio: hhmmToApi(data.jornada_inicio),
        jornada_fin: hhmmToApi(data.jornada_fin),
        sabado_habil: !!data.sabado_habil,
        sabado_inicio: data.sabado_habil ? hhmmToApi(data.sabado_inicio || "") : null,
        sabado_fin: data.sabado_habil ? hhmmToApi(data.sabado_fin || "") : null,
        domingo_habil: !!data.domingo_habil,
        domingo_inicio: data.domingo_habil ? hhmmToApi(data.domingo_inicio || "") : null,
        domingo_fin: data.domingo_habil ? hhmmToApi(data.domingo_fin || "") : null,
        festivo_habil: !!data.festivo_habil,
        festivo_inicio: data.festivo_habil ? hhmmToApi(data.festivo_inicio || "") : null,
        festivo_fin: data.festivo_habil ? hhmmToApi(data.festivo_fin || "") : null,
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
        sabado_habil: !!data.sabado_habil,
        sabado_inicio: data.sabado_habil ? hhmmToApi(data.sabado_inicio || "") : null,
        sabado_fin: data.sabado_habil ? hhmmToApi(data.sabado_fin || "") : null,
        domingo_habil: !!data.domingo_habil,
        domingo_inicio: data.domingo_habil ? hhmmToApi(data.domingo_inicio || "") : null,
        domingo_fin: data.domingo_habil ? hhmmToApi(data.domingo_fin || "") : null,
        festivo_habil: !!data.festivo_habil,
        festivo_inicio: data.festivo_habil ? hhmmToApi(data.festivo_inicio || "") : null,
        festivo_fin: data.festivo_habil ? hhmmToApi(data.festivo_fin || "") : null,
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
                  {/* Jornada L-V */}
                  <Field label="Inicio de jornada" required>
                    <Input type="time" step={60} {...register("jornada_inicio", { required: true })} />
                  </Field>
                  <Field label="Fin de jornada" required>
                    <Input type="time" step={60} {...register("jornada_fin", { required: true })} />
                  </Field>
                </HStack>
                {/* --- SÁBADO --- */}
                <Box borderWidth="1px" borderRadius="lg" p={3}>
                  <HStack justify="space-between">
                    <Heading size="sm">Sábado</Heading>
                    <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <input type="checkbox" {...methods.register("sabado_habil")} />
                      Habilitado
                    </label>
                  </HStack>
                  <HStack mt={3}>
                    <Field label="Inicio">
                      <Input
                        type="time"
                        step={60}
                        disabled={!methods.watch("sabado_habil")}
                        {...methods.register("sabado_inicio")}
                      />
                    </Field>
                    <Field label="Fin">
                      <Input
                        type="time"
                        step={60}
                        disabled={!methods.watch("sabado_habil")}
                        {...methods.register("sabado_fin")}
                      />
                    </Field>
                  </HStack>
                </Box>

                {/* --- DOMINGO --- */}
                <Box borderWidth="1px" borderRadius="lg" p={3}>
                  <HStack justify="space-between">
                    <Heading size="sm">Domingo</Heading>
                    <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <input type="checkbox" {...methods.register("domingo_habil")} />
                      Habilitado
                    </label>
                  </HStack>
                  <HStack mt={3}>
                    <Field label="Inicio">
                      <Input
                        type="time"
                        step={60}
                        disabled={!methods.watch("domingo_habil")}
                        {...methods.register("domingo_inicio")}
                      />
                    </Field>
                    <Field label="Fin">
                      <Input
                        type="time"
                        step={60}
                        disabled={!methods.watch("domingo_habil")}
                        {...methods.register("domingo_fin")}
                      />
                    </Field>
                  </HStack>
                </Box>
                {/* --- FESTIVO --- */}
                <Box borderWidth="1px" borderRadius="lg" p={3}>
                  <HStack justify="space-between">
                    <Heading size="sm">Festivo</Heading>
                    <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <input type="checkbox" {...methods.register("festivo_habil")} />
                      Habilitado
                    </label>
                  </HStack>
                  <HStack mt={3}>
                    <Field label="Inicio">
                      <Input
                        type="time"
                        step={60}
                        disabled={!methods.watch("festivo_habil")}
                        {...methods.register("festivo_inicio")}
                      />
                    </Field>
                    <Field label="Fin">
                      <Input
                        type="time"
                        step={60}
                        disabled={!methods.watch("festivo_habil")}
                        {...methods.register("festivo_fin")}
                      />
                    </Field>
                  </HStack>
                </Box>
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

// --- Modal de Festivo (alta/edición) ---
function FestivoModal({
  isOpen,
  onClose,
  zonaId,
  festivo,
  onSaved,
}: {
  isOpen: boolean
  onClose: () => void
  zonaId: string
  festivo?: Festivo | null
  onSaved?: () => void
}) {
  const { showSuccessToast, showErrorToast } = useCustomToast()

  type FormFestivo = {
    recurrente: boolean
    fecha: string
    dia?: string
    mes?: string
    descripcion?: string
  }

  const methods = useForm<FormFestivo>({
    defaultValues: {
      recurrente: !!festivo?.recurrente,
      fecha:
        festivo?.fecha ??
        new Date().toISOString().slice(0, 10),
      dia: festivo?.dia != null ? String(festivo.dia) : "",
      mes: festivo?.mes != null ? String(festivo.mes) : "",
      descripcion: festivo?.descripcion ?? "",
    },
    mode: "onBlur",
  })

  const { handleSubmit, register, reset, watch, formState: { isSubmitting } } = methods
  const isRecurrente = watch("recurrente")

  useEffect(() => {
    reset({
      recurrente: !!festivo?.recurrente,
      fecha:
        festivo?.fecha ??
        new Date().toISOString().slice(0, 10),
      dia: festivo?.dia != null ? String(festivo.dia) : "",
      mes: festivo?.mes != null ? String(festivo.mes) : "",
      descripcion: festivo?.descripcion ?? "",
    })
  }, [festivo, reset])

  const save = async (values: FormFestivo) => {
    const base = (OpenAPI as any)?.BASE || ""
    const url = `${String(base).replace(/\/$/, "")}/festivos/`
    const headers: Record<string, string> = { "Content-Type": "application/json" }
    const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"

    // Construcción de payload según recurrente vs fecha concreta
    const payload: any = values.recurrente
      ? {
        recurrente: true,
        dia: values.dia ? Number(values.dia) : null,
        mes: values.mes ? Number(values.mes) : null,
        fecha: null,
        descripcion: values.descripcion ?? "",
        zona_id: zonaId,
      }
      : {
        recurrente: false,
        fecha: values.fecha,
        dia: null,
        mes: null,
        descripcion: values.descripcion ?? "",
        zona_id: zonaId,
      }

    try {
      let resp: Response
      if (festivo?.id) {
        resp = await fetch(`${url}${festivo.id}`, {
          method: "PUT",
          credentials: cred as RequestCredentials,
          headers,
          body: JSON.stringify(payload),
        })
      } else {
        resp = await fetch(url, {
          method: "POST",
          credentials: cred as RequestCredentials,
          headers,
          body: JSON.stringify(payload),
        })
      }
      if (!resp.ok) throw new Error(await resp.text())
      showSuccessToast(festivo?.id ? "Festivo actualizado" : "Festivo creado")
      onSaved?.()
      onClose()
    } catch {
      showErrorToast("No se pudo guardar el festivo")
    }
  }

  return (
    <DialogRoot open={isOpen} onOpenChange={({ open }) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={handleSubmit(save)}>
          <DialogHeader>
            <DialogTitle>{festivo ? "Editar festivo" : "Nuevo festivo"}</DialogTitle>
          </DialogHeader>
          <DialogBody>
            <VStack gap={4} align="stretch">
              <Checkbox checked={isRecurrente} onCheckedChange={({ checked }) => methods.setValue("recurrente", Boolean(checked), { shouldDirty: true })}>
                Recurrente anual
              </Checkbox>

              {!isRecurrente ? (
                <Field label="Fecha" required>
                  <Input type="date" {...register("fecha", { required: !isRecurrente })} />
                </Field>
              ) : (
                <HStack>
                  <Field label="Día" required>
                    <Input
                      type="number"
                      min={1}
                      max={31}
                      step={1}
                      {...register("dia", { required: isRecurrente })}
                    />
                  </Field>
                  <Field label="Mes" required>
                    <Input
                      type="number"
                      min={1}
                      max={12}
                      step={1}
                      {...register("mes", { required: isRecurrente })}
                    />
                  </Field>
                </HStack>
              )}

              <Field label="Descripción (opcional)">
                <Input {...register("descripcion")} placeholder="Ej.: Día de la Comunidad" />
              </Field>
            </VStack>
          </DialogBody>
          <DialogFooter gap={2}>
            <Button variant="ghost" onClick={onClose} type="button">Cancelar</Button>
            <Button type="submit" loading={isSubmitting}>{festivo ? "Guardar" : "Crear"}</Button>
          </DialogFooter>
        </form>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

// --- Modal listado/gestión de festivos por zona ---
function FestivosListModal({
  isOpen,
  onClose,
  zona,
}: {
  isOpen: boolean
  onClose: () => void
  zona: ZonaGeograficaRead
}) {
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [openFestivoModal, setOpenFestivoModal] = useState(false)
  const [festivoSel, setFestivoSel] = useState<Festivo | null>(null)

  const base = (OpenAPI as any)?.BASE || ""
  const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"

  const { data: festivosZona, isLoading, refetch } = useQuery({
    queryKey: ["festivos-zona", zona.id],
    queryFn: async () => {
      const url = `${String(base).replace(/\/$/, "")}/festivos/?zona_id=${zona.id}`
      const resp = await fetch(url, { credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      return (await resp.json()) as Festivo[]
    },
    enabled: !!zona?.id,
  })

  const deleteFestivo = async (id: string) => {
    try {
      const url = `${String(base).replace(/\/$/, "")}/festivos/${id}`
      const resp = await fetch(url, { method: "DELETE", credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      showSuccessToast("Festivo eliminado")
      refetch()
    } catch {
      showErrorToast("No se pudo eliminar el festivo")
    }
  }

  const fechaLabel = (f: Festivo) => {
    if (f.recurrente) {
      return `${pad2(f.dia)} / ${pad2(f.mes)} · anual`
    }
    return f.fecha ? String(f.fecha) : "—"
  }

  return (
    <DialogRoot open={isOpen} onOpenChange={({ open }) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Festivos · {zona.nombre}</DialogTitle>
        </DialogHeader>
        <DialogBody>
          <Flex justify="end" mb={3}>
            <Button
              onClick={() => { setFestivoSel(null); setOpenFestivoModal(true) }}
            >
              <HStack gap={2}><FiPlus /><span>Nuevo festivo</span></HStack>
            </Button>
          </Flex>

          {isLoading ? (
            <Flex justify="center" py={6}><Spinner /></Flex>
          ) : (
            <>
              <Table.Root>
                <Table.Header>
                  <Table.Row>
                    <Table.ColumnHeader>Fecha / Regla</Table.ColumnHeader>
                    <Table.ColumnHeader>Descripción</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Acciones</Table.ColumnHeader>
                  </Table.Row>
                </Table.Header>
                <Table.Body>
                  {(festivosZona ?? []).map((f) => (
                    <Table.Row key={f.id}>
                      <Table.Cell>{fechaLabel(f)}</Table.Cell>
                      <Table.Cell>{f.descripcion || "—"}</Table.Cell>
                      <Table.Cell>
                        <HStack justify="end" gap={2}>
                          <IconButton
                            aria-label="Editar"
                            size="xs"
                            variant="ghost"
                            onClick={() => { setFestivoSel(f); setOpenFestivoModal(true) }}
                          >
                            <FiEdit2 />
                          </IconButton>
                          <IconButton
                            aria-label="Eliminar"
                            size="xs"
                            variant="ghost"
                            onClick={() => deleteFestivo(String(f.id))}
                          >
                            <FiTrash2 />
                          </IconButton>
                        </HStack>
                      </Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Root>

              {(festivosZona ?? []).length === 0 && (
                <Text color="gray.600" mt={3}>No hay festivos cargados para esta zona.</Text>
              )}
            </>
          )}
        </DialogBody>
        <DialogFooter>
          <Button variant="subtle" onClick={onClose}>Cerrar</Button>
        </DialogFooter>

        {/* Modal alta/edición */}
        <FestivoModal
          isOpen={openFestivoModal}
          onClose={() => setOpenFestivoModal(false)}
          zonaId={String(zona.id)}
          festivo={festivoSel}
          onSaved={() => refetch()}
        />

        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

function FestivosResumenCell({
  zona,
  onGestionar,
}: { zona: ZonaGeograficaRead; onGestionar: () => void }) {
  const base = (OpenAPI as any)?.BASE || ""
  const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"

  const { data: festivosZona } = useQuery({
    queryKey: ["festivos-zona-resumen", zona.id],
    queryFn: async () => {
      const url = `${String(base).replace(/\/$/, "")}/festivos/?zona_id=${zona.id}`
      const resp = await fetch(url, { credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      return (await resp.json()) as Festivo[]
    },
    enabled: !!zona?.id,
    staleTime: 60_000,
  })

  const festivosPendientesStr = useMemo(() => {
    const hoy = new Date()
    const y = hoy.getFullYear()
    const inicioHoy = new Date(y, hoy.getMonth(), hoy.getDate())

    const parseISO = (s: string) => {
      const [yy, mm, dd] = s.split("-").map(Number)
      return new Date(yy, mm - 1, dd)
    }

    const próximos = (festivosZona ?? [])
      .map((f) => {
        if (f.recurrente) {
          if (f.mes == null || f.dia == null) return null
          const d = new Date(y, Number(f.mes) - 1, Number(f.dia))
          return d >= inicioHoy ? d : null
        }
        if (!f.fecha) return null
        const d = parseISO(f.fecha)
        return d.getFullYear() === y && d >= inicioHoy ? d : null
      })
      .filter((d): d is Date => d !== null)
      .sort((a, b) => a.getTime() - b.getTime())
      .map((d) => `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}`)

    return próximos
  }, [festivosZona])

  return (
    <HStack justify="end" gap={3}>
      <Text fontSize="sm" color="fg.muted" textAlign="right">
        {festivosPendientesStr.length ? festivosPendientesStr.join(" · ") : "—"}
      </Text>
      <Button size="xs" onClick={onGestionar}>
        <HStack gap={2}><FiCalendar /><span>Gestionar</span></HStack>
      </Button>
    </HStack>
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

  // Festivos: modal de gestión por zona
  const [openFestivosList, setOpenFestivosList] = useState(false)
  const [zonaFestivosSel, setZonaFestivosSel] = useState<ZonaGeograficaRead | null>(null)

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
                      <Table.ColumnHeader textAlign="right">Festivos</Table.ColumnHeader>
                      <Table.ColumnHeader />
                    </Table.Row>
                  </Table.Header>
                  <Table.Body>
                    {(zonas ?? []).map((z) => (
                      <Table.Row
                        key={z.id}
                        _hover={{ bg: "gray.50" }}
                      >
                        <Table.Cell onClick={() => setZonaSel(z)} style={{ cursor: "pointer" }}>
                          <Text fontWeight="semibold">{z.nombre}</Text>
                        </Table.Cell>
                        <Table.Cell textAlign="right" onClick={() => setZonaSel(z)} style={{ cursor: "pointer" }}>
                          <VStack align="end" gap={0}>
                            <Text fontSize="md">
                              L-V: {apiToHHMM(z.jornada_inicio)} — {apiToHHMM(z.jornada_fin)}
                            </Text>
                            <Text fontSize="medium" color="fg.muted">
                              Sáb: {(z as any)?.sabado_habil
                                ? `${apiToHHMM((z as any)?.sabado_inicio)} — ${apiToHHMM((z as any)?.sabado_fin)}`
                                : "cerrado"}
                            </Text>
                            <Text fontSize="medium" color="fg.muted">
                              Dom: {(z as any)?.domingo_habil
                                ? `${apiToHHMM((z as any)?.domingo_inicio)} — ${apiToHHMM((z as any)?.domingo_fin)}`
                                : "cerrado"} · Festivo: {(z as any)?.festivo_habil
                                  ? `${apiToHHMM((z as any)?.festivo_inicio)} — ${apiToHHMM((z as any)?.festivo_fin)}`
                                  : "cerrado"}
                            </Text>
                          </VStack>
                        </Table.Cell>

                        {/* Nueva columna: Festivos (gestión inline por zona) */}
                        <Table.Cell textAlign="right">
                          <FestivosResumenCell
                            zona={z}
                            onGestionar={() => { setZonaFestivosSel(z); setOpenFestivosList(true) }}
                          />
                        </Table.Cell>

                        <Table.Cell>
                          <HStack justify="end" gap={2}>
                            <IconButton
                              aria-label="Editar"
                              size="xs"
                              variant="ghost"
                              onClick={() => { setZonaSel(z); setOpenZonaModal(true) }}
                            >
                              <FiEdit2 />
                            </IconButton>
                            <IconButton
                              aria-label="Eliminar"
                              size="xs"
                              variant="ghost"
                              onClick={() => deleteZona.mutate(z.id)}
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
        onSaved={() => { }}
      />

      <ZonaModal
        isOpen={openZonaModal}
        onClose={() => setOpenZonaModal(false)}
        zona={zonaSel}
        onSaved={() => { }}
      />

      {/* Modal de gestión de festivos por zona (desde la columna "Festivos") */}
      {zonaFestivosSel && (
        <FestivosListModal
          isOpen={openFestivosList}
          onClose={() => setOpenFestivosList(false)}
          zona={zonaFestivosSel}
        />
      )}

      {servicioSel && (
        <RequerimientoModal
          isOpen={openReqModal}
          onClose={() => setOpenReqModal(false)}
          tipoServicioId={servicioSel.id}
          req={reqSel}
          onSaved={() => { }}
        />
      )}
    </Container>
  )
}

// --- Modal de Requerimiento ---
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

