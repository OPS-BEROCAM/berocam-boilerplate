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
  Badge,
  NativeSelect,
  useBreakpointValue,
} from "@chakra-ui/react"
import { Checkbox } from "@/components/ui/checkbox"
import { FiEdit2, FiPlus, FiTrash2, FiCalendar } from "react-icons/fi"

import {
  ServiciosService,
  ZonasGeograficasService,
  OpcionesServicioService,
  OpcionServicioRead,
  ServicioOut,
  TipoServicioRecursoRead,
  ZonaGeograficaRead,
  RecursosService,
  OpenAPI,
  RequisitosOpcionService,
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

const apiToHHMM = (t?: string | null) => (t ? t.slice(0, 5) : "")
const hhmmToApi = (t: string) => (t?.length === 5 ? `${t}:00` : t || "")
const pad2 = (n?: number | null) => (n == null ? "" : String(n).padStart(2, "0"))
const dateYMD = (d?: string | null) => (d ? String(d).slice(0, 10) : "—")

type OpcionRequisito = {
  id: string
  opcion_servicio_id: string
  tipo_recurso: string
  cantidad: number
  duracion: number
  buffer: number
}

const apiBase = (OpenAPI as any)?.BASE || ""
const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"
const baseUrl = String(apiBase).replace(/\/$/, "")

async function eliminarRequisito(requisitoId: string) {
  const r = await fetch(`${baseUrl}/requisitos-opcion/${requisitoId}`, {
    method: "DELETE",
    credentials: cred as RequestCredentials,
  })
  if (!r.ok) throw new Error(await r.text())
}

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

type ServicioForm = {
  nombre: string
  descripcion?: string | null
  restricciones_cobertura?: string | null
  condiciones_especiales?: string | null
  fecha_inicio?: string | null
  fecha_fin?: string | null
  activo?: boolean | null
  orden?: number | null
}

export const DominioPlanningSettingsRoute = createRoute({
  path: "/planning/settings",
  getParentRoute: () => DominioLayoutRoute,
  component: PlanningSettingsServicesPage,
})

type ZonaForm = {
  nombre: string
  descripcion?: string
  jornada_inicio: string
  jornada_fin: string
  sabado_habil?: boolean
  sabado_inicio?: string
  sabado_fin?: string
  domingo_habil?: boolean
  domingo_inicio?: string
  domingo_fin?: string
  festivo_habil?: boolean
  festivo_inicio?: string
  festivo_fin?: string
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
      descripcion: (zona as any)?.descripcion ?? "",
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
      descripcion: (zona as any)?.descripcion ?? "",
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
        descripcion: (data.descripcion ?? null) as any,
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
        descripcion: (data.descripcion ?? null) as any,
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
                <Field label="Descripción (opcional)">
                  <textarea
                    {...register("descripcion")}
                    rows={3}
                    style={{
                      width: "100%",
                      padding: "8px",
                      border: "1px solid var(--chakra-colors-gray-300)",
                      borderRadius: "6px",
                      resize: "vertical",
                      fontFamily: "inherit",
                      fontSize: "14px",
                      lineHeight: 1.4,
                    }}
                    placeholder="Detalles de la zona, notas internas, etc."
                  />
                </Field>

                <HStack>
                  <Field label="Inicio de jornada" required>
                    <Input type="time" step={60} {...register("jornada_inicio", { required: true })} />
                  </Field>
                  <Field label="Fin de jornada" required>
                    <Input type="time" step={60} {...register("jornada_fin", { required: true })} />
                  </Field>
                </HStack>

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
                      <Input type="time" step={60} disabled={!methods.watch("sabado_habil")} {...methods.register("sabado_inicio")} />
                    </Field>
                    <Field label="Fin">
                      <Input type="time" step={60} disabled={!methods.watch("sabado_habil")} {...methods.register("sabado_fin")} />
                    </Field>
                  </HStack>
                </Box>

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
                      <Input type="time" step={60} disabled={!methods.watch("domingo_habil")} {...methods.register("domingo_inicio")} />
                    </Field>
                    <Field label="Fin">
                      <Input type="time" step={60} disabled={!methods.watch("domingo_habil")} {...methods.register("domingo_fin")} />
                    </Field>
                  </HStack>
                </Box>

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
                      <Input type="time" step={60} disabled={!methods.watch("festivo_habil")} {...methods.register("festivo_inicio")} />
                    </Field>
                    <Field label="Fin">
                      <Input type="time" step={60} disabled={!methods.watch("festivo_habil")} {...methods.register("festivo_fin")} />
                    </Field>
                  </HStack>
                </Box>
              </VStack>
            </DialogBody>
            <DialogFooter gap={2}>
              <Button variant="ghost" onClick={onClose} type="button">Cancelar</Button>
              <Button type="submit" loading={isSubmitting}>{zona ? "Guardar" : "Crear"}</Button>
            </DialogFooter>
          </form>
        </FormProvider>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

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
      restricciones_cobertura: (servicio as any)?.restricciones_cobertura ?? "",
      condiciones_especiales: (servicio as any)?.condiciones_especiales ?? "",
      fecha_inicio: (servicio as any)?.fecha_inicio ?? "",
      fecha_fin: (servicio as any)?.fecha_fin ?? "",
      activo: (servicio as any)?.activo ?? true,
      orden: (servicio as any)?.orden ?? 0,
    },
    mode: "onBlur",
  })
  const { register, handleSubmit, reset, formState: { isSubmitting } } = methods

  useEffect(() => {
    reset({
      nombre: servicio?.nombre ?? "",
      descripcion: (servicio as any)?.descripcion ?? "",
      restricciones_cobertura: (servicio as any)?.restricciones_cobertura ?? "",
      condiciones_especiales: (servicio as any)?.condiciones_especiales ?? "",
      fecha_inicio: (servicio as any)?.fecha_inicio ?? "",
      fecha_fin: (servicio as any)?.fecha_fin ?? "",
      activo: (servicio as any)?.activo ?? true,
      orden: (servicio as any)?.orden ?? 0,
    })
  }, [servicio, reset])

  const toNullIfEmpty = (v?: string | null) =>
    v && String(v).trim() !== "" ? v : null

  const createMutation = useMutation({
    mutationFn: (data: ServicioForm) =>
      ServiciosService.serviciosCrearServicio({
        nombre: data.nombre,
        descripcion: (data.descripcion ?? "") as any,
        restricciones_cobertura: (data.restricciones_cobertura ?? "") as any,
        condiciones_especiales: (data.condiciones_especiales ?? "") as any,
        fecha_inicio: toNullIfEmpty(data.fecha_inicio) as any,
        fecha_fin: toNullIfEmpty(data.fecha_fin) as any,
        activo: (data.activo ?? true) as any,
        orden: (data.orden ?? 0) as any,
      }),
    onSuccess: () => {
      showSuccessToast("Servicio creado")
      qc.invalidateQueries({ queryKey: ["servicios"] })
      onSaved?.()
      onClose()
    },
    onError: () => showErrorToast("No se pudo crear el servicio"),
  })

  const updateMutation = useMutation({
    mutationFn: (data: ServicioForm) =>
      ServiciosService.serviciosActualizarServicio(servicio!.id, {
        nombre: data.nombre,
        descripcion: (data.descripcion ?? "") as any,
        restricciones_cobertura: (data.restricciones_cobertura ?? "") as any,
        condiciones_especiales: (data.condiciones_especiales ?? "") as any,
        fecha_inicio: toNullIfEmpty(data.fecha_inicio) as any,
        fecha_fin: toNullIfEmpty(data.fecha_fin) as any,
        activo: (data.activo ?? true) as any,
        orden: (data.orden ?? 0) as any,
      }),
    onSuccess: () => {
      showSuccessToast("Servicio actualizado")
      qc.invalidateQueries({ queryKey: ["servicios"] })
      onSaved?.()
      onClose()
    },
    onError: () => showErrorToast("No se pudo actualizar el servicio"),
  })

  const onSubmit = (values: ServicioForm) => {
    if (servicio?.id) return updateMutation.mutate(values)
    return createMutation.mutate(values)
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
                <Field label="Restricciones de cobertura">
                  <Input {...register("restricciones_cobertura")} />
                </Field>
                <Field label="Condiciones especiales">
                  <Input {...register("condiciones_especiales")} />
                </Field>
                <Field label="Orden">
                  <Input
                    type="number"
                    min={0}
                    step={1}
                    {...register("orden", {
                      setValueAs: (v) => {
                        const n = Number(v)
                        return Number.isFinite(n) ? Math.max(0, Math.trunc(n)) : 0
                      },
                    })}
                  />
                </Field>
                <HStack>
                  <Field label="Fecha inicio">
                    <Input type="date" {...register("fecha_inicio", {
                      setValueAs: (v) => (v && String(v).trim() !== "" ? v : null),
                    })} />
                  </Field>
                  <Field label="Fecha fin">
                    <Input type="date" {...register("fecha_fin", {
                      setValueAs: (v) => (v && String(v).trim() !== "" ? v : null),
                    })}
                    />
                  </Field>
                </HStack>
                <Checkbox
                  checked={!!methods.watch("activo")}
                  onCheckedChange={({ checked }) =>
                    methods.setValue("activo", Boolean(checked), { shouldDirty: true })
                  }
                >
                  Activo
                </Checkbox>
              </VStack>
            </DialogBody>
            <DialogFooter gap={2}>
              <Button variant="ghost" onClick={onClose} type="button">Cancelar</Button>
              <Button type="submit" loading={isSubmitting}>{servicio ? "Guardar" : "Crear"}</Button>
            </DialogFooter>
          </form>
        </FormProvider>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

function OpcionModal({
  isOpen,
  onClose,
  servicioId,
  opcion,
  onSaved,
}: {
  isOpen: boolean
  onClose: () => void
  servicioId: string
  opcion?: OpcionServicioRead | null
  onSaved?: () => void
}) {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const methods = useForm<{
    descripcion: string
    regla_precio?: string | null
    activo: boolean
    repetir_cada?: number | null
    orden?: number | null
  }>({
    defaultValues: {
      descripcion: opcion?.descripcion ?? "",
      regla_precio: opcion?.regla_precio ?? "",
      activo: Boolean(opcion?.activo),
      repetir_cada: (opcion as any)?.repetir_cada ?? null,
      orden: (opcion as any)?.orden ?? 0,
    },
    mode: "onBlur",
  })
  const { register, handleSubmit, reset, formState: { isSubmitting } } = methods

  useEffect(() => {
    reset({
      descripcion: opcion?.descripcion ?? "",
      regla_precio: opcion?.regla_precio ?? "",
      activo: Boolean(opcion?.activo),
      repetir_cada: (opcion as any)?.repetir_cada ?? null,
      orden: (opcion as any)?.orden ?? 0,
    })
  }, [opcion, reset])

  const onSubmit = async (values: {
    descripcion: string
    regla_precio?: string | null
    activo: boolean
    repetir_cada?: number | null
    orden?: number | null
  }) => {
    try {
      const payload: any = {
        descripcion: values.descripcion,
        regla_precio: values.regla_precio ?? null,
        activo: Boolean(values.activo),
        repetir_cada: values.repetir_cada ?? null,
        orden: values.orden ?? 0,
      }
      if (opcion?.id) {
        await OpcionesServicioService.opcionesServicioActualizarOpcion(opcion.id, payload)
      } else {
        await OpcionesServicioService.opcionesServicioCrearOpcion(servicioId, payload)
      }
      showSuccessToast(opcion?.id ? "Opción actualizada" : "Opción creada")
      qc.invalidateQueries({ queryKey: ["opciones", servicioId] })
      onSaved?.()
      onClose()
    } catch (e) {
      showErrorToast("No se pudo guardar la opción")
    }
  }

  const activoServicio = methods.watch("activo");

  return (
    <DialogRoot open={isOpen} onOpenChange={({ open }) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={handleSubmit(onSubmit)}>
          <DialogHeader><DialogTitle>{opcion ? "Editar opción" : "Nueva opción"}</DialogTitle></DialogHeader>
          <DialogBody>
            <VStack gap={4} align="stretch">
              <Field label="Descripción" required>
                <Input {...register("descripcion", { required: "Requerido" })} placeholder="Mañana / Tramo 1 / Express..." />
              </Field>
              <Field label="Regla de precio">
                <Input {...register("regla_precio")} placeholder='Ej: "10€/m2 si > 50 m2"' />
              </Field>
              <HStack>
                <Field label="Repetir cada (días)">
                  <Box w="120px">
                    <Input
                      type="number"
                      min={0}
                      step={1}
                      {...register("repetir_cada", {
                        setValueAs: (v) => {
                          const n = Number(v)
                          if (!Number.isFinite(n) || n <= 0) return null
                          return Math.trunc(n)
                        }
                      })}
                      placeholder="(vacío = sin repetición)"
                    />
                  </Box>
                </Field>
                <Field label="Orden">
                  <Box w="120px">
                    <Input
                      type="number"
                      min={0}
                      step={1}
                      {...register("orden", {
                        setValueAs: (v) => {
                          const n = Number(v)
                          return Number.isFinite(n) ? Math.max(0, Math.trunc(n)) : 0
                        },
                      })}
                    />
                  </Box>
                </Field>
              </HStack>

              <Checkbox
                checked={!!activoServicio}
                onCheckedChange={({ checked }) =>
                  methods.setValue("activo", Boolean(checked), { shouldDirty: true })
                }
              >
                Activo
              </Checkbox>
            </VStack>
          </DialogBody>
          <DialogFooter gap={2}>
            <Button variant="ghost" onClick={onClose} type="button">Cancelar</Button>
            <Button type="submit" loading={isSubmitting}>{opcion ? "Guardar" : "Crear"}</Button>
          </DialogFooter>
        </form>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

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
  const qc = useQueryClient();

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
      fecha: festivo?.fecha ?? new Date().toISOString().slice(0, 10),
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
      fecha: festivo?.fecha ?? new Date().toISOString().slice(0, 10),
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
      qc.invalidateQueries({ queryKey: ["festivos-zona", zonaId] });
      qc.invalidateQueries({ queryKey: ["festivos-zona-resumen", zonaId] });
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
                    <Input type="number" min={1} max={31} step={1} {...register("dia", { required: isRecurrente })} />
                  </Field>
                  <Field label="Mes" required>
                    <Input type="number" min={1} max={12} step={1} {...register("mes", { required: isRecurrente })} />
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

function FestivosListModal({
  isOpen,
  onClose,
  zona,
}: {
  isOpen: boolean
  onClose: () => void
  zona: ZonaGeograficaRead
}) {
  const qc = useQueryClient()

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
      qc.invalidateQueries({ queryKey: ["festivos-zona", zona.id] });
      qc.invalidateQueries({ queryKey: ["festivos-zona-resumen", zona.id] });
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
            <Button onClick={() => { setFestivoSel(null); setOpenFestivoModal(true) }}>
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
                          <IconButton aria-label="Editar" size="xs" variant="ghost" onClick={() => { setFestivoSel(f); setOpenFestivoModal(true) }}>
                            <FiEdit2 />
                          </IconButton>
                          <IconButton aria-label="Eliminar" size="xs" variant="ghost" onClick={() => deleteFestivo(String(f.id))}>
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

    const proximos = (festivosZona ?? [])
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

    return proximos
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
    <Box
      borderWidth="1px"
      borderRadius="lg"
      bg="white"
      h="full"
      flex="1 1 0"
      minW={0}
      minH={0}
      display="flex"
      flexDirection="column"
      overflow="hidden"
    >
      <Box px={4} py={3} borderBottomWidth="1px" flexShrink={0}>
        <HStack justify="space-between" align="center">
          {typeof title === "string" ? <Heading size="md">{title}</Heading> : title}
          {right}
        </HStack>
      </Box>
      <Box
        p={4}
        flex="1 1 auto"
        minH={0}
        overflowY="auto"
        style={{ WebkitOverflowScrolling: "touch" }}
      >
        {children}
      </Box>
    </Box>
  )
}

function ConfirmDialog({
  open,
  title,
  message,
  confirmText = "Eliminar",
  cancelText = "Cancelar",
  onConfirm,
  onClose,
}: {
  open: boolean
  title: string
  message?: string
  confirmText?: string
  cancelText?: string
  onConfirm: () => void
  onClose: () => void
}) {
  return (
    <DialogRoot open={open} onOpenChange={({ open }) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>
        <DialogBody>
          <Text>{message || "¿Seguro que quieres continuar?"}</Text>
        </DialogBody>
        <DialogFooter gap={2}>
          <Button variant="ghost" onClick={onClose}>{cancelText}</Button>
          <Button onClick={onConfirm}>{confirmText}</Button>
        </DialogFooter>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

export default function PlanningSettingsServicesPage() {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const { data: zonas, isLoading: loadingZonas } = useQuery({
    queryKey: ["zonas"],
    queryFn: () => ZonasGeograficasService.zonasGeograficasListarZonas(),
    staleTime: 5 * 60_000,
  })

  const [zonaSel, setZonaSel] = useState<ZonaGeograficaRead | null>(null)
  const [openZonaModal, setOpenZonaModal] = useState(false)
  const [openConfirmDeleteZona, setOpenConfirmDeleteZona] = useState(false)
  const [zonaToDelete, setZonaToDelete] = useState<ZonaGeograficaRead | null>(null)

  const [openFestivosList, setOpenFestivosList] = useState(false)
  const [zonaFestivosSel, setZonaFestivosSel] = useState<ZonaGeograficaRead | null>(null)

  const deleteZonaCascade = useMutation({
    mutationFn: async (id: string) => {
      try {
        await ZonasGeograficasService.zonasGeograficasEliminarZona(id)
        return
      } catch {}
      try {
        const festivosResp = await fetch(`${baseUrl}/festivos/?zona_id=${id}`, { credentials: cred as RequestCredentials })
        if (festivosResp.ok) {
          const festivos: Array<{ id: string }> = await festivosResp.json()
          await Promise.allSettled(
            festivos.map((f) =>
              fetch(`${baseUrl}/festivos/${f.id}`, { method: "DELETE", credentials: cred as RequestCredentials })
            )
          )
        }
      } catch {}
      const r = await fetch(`${baseUrl}/zonas-geograficas/${id}`, { method: "DELETE", credentials: cred as RequestCredentials })
      if (!r.ok) throw new Error(await r.text())
    },
    onSuccess: (_data, id) => {
      showSuccessToast("Zona eliminado")
      qc.invalidateQueries({ queryKey: ["zonas"] })
      qc.invalidateQueries({ queryKey: ["festivos-zona", id] })
      qc.invalidateQueries({ queryKey: ["festivos-zona-resumen", id] })
    },
    onError: (e: any) => {
      showErrorToast(e?.message || "No se pudo eliminar la zona")
    },
  })

  const { data: servicios, isLoading: loadingServicios } = useQuery({
    queryKey: ["servicios"],
    queryFn: () => ServiciosService.serviciosListarServicios(),
    staleTime: 5 * 60_000,
  })

  const [servicioSel, setServicioSel] = useState<ServicioOut | null>(null)
  const [openServicioModal, setOpenServicioModal] = useState(false)
  const [openDeleteServicio, setOpenDeleteServicio] = useState(false)
  const [servicioDel, setServicioDel] = useState<ServicioOut | null>(null)

  const deleteServicio = useMutation({
    mutationFn: (id: string) => ServiciosService.serviciosEliminarServicio(id),
    onSuccess: () => {
      showSuccessToast("Servicio eliminado")
      qc.invalidateQueries({ queryKey: ["servicios"] })
      if (servicioSel?.id === servicioDel?.id) {
        setServicioSel(null)
        setOpcionSel(null)
      }
      setOpenDeleteServicio(false)
      setServicioDel(null)
    },
    onError: () => showErrorToast("No se pudo eliminar el servicio"),
  })

  const [opcionSel, setOpcionSel] = useState<OpcionServicioRead | null>(null);
  const [openOpcionModal, setOpenOpcionModal] = useState(false)
  const [openReqModal, setOpenReqModal] = useState(false)
  const [reqSel, setReqSel] = useState<TipoServicioRecursoRead | null>(null)
  const [opcionToDelete, setOpcionToDelete] = useState<OpcionServicioRead | null>(null);
  const [openConfirmDeleteOpcion, setOpenConfirmDeleteOpcion] = useState(false)
  const [reqToDelete, setReqToDelete] = useState<OpcionRequisito | null>(null)
  const [openConfirmDeleteReq, setOpenConfirmDeleteReq] = useState(false)

  const { data: opciones, isLoading: loadingOpciones } = useQuery({
    queryKey: ["opciones", servicioSel?.id],
    queryFn: () => OpcionesServicioService.opcionesServicioListarOpcionesPorServicio(servicioSel!.id),
    staleTime: 60_000,
    enabled: !!servicioSel?.id,
  })

  const { data: requisitosOpcion, isLoading: loadingReqsOpcion } = useQuery({
    queryKey: ["requisitos-opcion", opcionSel?.id],
    queryFn: () => RequisitosOpcionService.requisitosOpcionListarRequisitos(opcionSel!.id),
    staleTime: 60_000,
    enabled: !!opcionSel?.id,
  })

  const deleteOpcion = useMutation({
    mutationFn: (id: string) => OpcionesServicioService.opcionesServicioEliminarOpcion(id),
    onSuccess: () => {
      showSuccessToast("Opción eliminada")
      setOpcionSel(null)
      qc.invalidateQueries({ queryKey: ["opciones", servicioSel?.id] })
    },
    onError: () => showErrorToast("No se pudo eliminar la opción"),
  })

  const deleteReqNew = useMutation({
    mutationFn: (id: string) => eliminarRequisito(id),
    onSuccess: () => {
      showSuccessToast("Requerimiento eliminado")
      if (opcionSel?.id) qc.invalidateQueries({ queryKey: ["requisitos-opcion", opcionSel.id] })
    },
    onError: () => showErrorToast("No se pudo eliminar el requerimiento"),
  })

  const isMobile = useBreakpointValue({ base: true, lg: false }) ?? false
  const [mobilePane, setMobilePane] = useState<'tipos' | 'opciones' | 'reqs'>('tipos')

  useEffect(() => {
    if (!servicioSel && mobilePane !== 'tipos') setMobilePane('tipos')
  }, [servicioSel, mobilePane])
  useEffect(() => {
    if (!opcionSel && mobilePane === 'reqs') setMobilePane(servicioSel ? 'opciones' : 'tipos')
  }, [opcionSel, servicioSel, mobilePane])

  return (
    <Flex direction="column" h="100dvh" overflow="hidden">
      <Container
        maxW="full"
        flex="1"
        display="flex"
        flexDirection="column"
        minH={0}
        overflow="hidden"
        px={{ base: 3, md: 6 }}
      >
        <Heading
          size="lg"
          textAlign={{ base: "center", md: "left" }}
          
          pb={{ base: 2, md: 4 }}
          flexShrink={0}
        >
          Configuración · Jornada por zona, Tipos de servicio & Requerimientos
        </Heading>

        <Box flex="1" minH={0} overflow="hidden">
          <Tabs.Root defaultValue="zonas" variant="subtle" display="flex" flexDirection="column" h="full" minH={0}>
            <Tabs.List overflowX="auto" flexWrap="nowrap" flexShrink={0}>
              <Tabs.Trigger value="zonas">Jornada por zona</Tabs.Trigger>
              <Tabs.Trigger value="servicios">Tipos de servicios y requerimientos</Tabs.Trigger>
            </Tabs.List>

            <Tabs.Content value="zonas" display="flex" h="full" minH={0}>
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
                    <Box overflow="auto" maxW="100%" minH={0}>
                      <Table.Root minW="900px">
                        <Table.Header>
                          <Table.Row>
                            <Table.ColumnHeader>Nombre</Table.ColumnHeader>
                            <Table.ColumnHeader>Descripción</Table.ColumnHeader>
                            <Table.ColumnHeader textAlign="right">Jornada</Table.ColumnHeader>
                            <Table.ColumnHeader textAlign="right">Festivos</Table.ColumnHeader>
                            <Table.ColumnHeader />
                          </Table.Row>
                        </Table.Header>
                        <Table.Body>
                          {(zonas ?? []).map((z) => (
                            <Table.Row key={z.id} _hover={{ bg: "gray.50" }}>
                              <Table.Cell onClick={() => setZonaSel(z)} style={{ cursor: "pointer" }}>
                                <Text fontWeight="semibold">{z.nombre}</Text>
                              </Table.Cell>
                              <Table.Cell onClick={() => setZonaSel(z)} style={{ cursor: "pointer", maxWidth: 420 }}>
                                <Text title={(z as any)?.descripcion ?? ""}>
                                  {(z as any)?.descripcion ?? "—"}
                                </Text>
                              </Table.Cell>
                              <Table.Cell textAlign="right" onClick={() => setZonaSel(z)} style={{ cursor: "pointer" }}>
                                <VStack align="end" gap={0}>
                                  <Text fontSize="md">L-V: {apiToHHMM(z.jornada_inicio)} — {apiToHHMM(z.jornada_fin)}</Text>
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

                              <Table.Cell textAlign="right">
                                <FestivosResumenCell
                                  zona={z}
                                  onGestionar={() => { setZonaFestivosSel(z); setOpenFestivosList(true) }}
                                />
                              </Table.Cell>

                              <Table.Cell>
                                <HStack justify="end" gap={2}>
                                  <IconButton aria-label="Editar" size="xs" variant="ghost" onClick={() => { setZonaSel(z); setOpenZonaModal(true) }}>
                                    <FiEdit2 />
                                  </IconButton>
                                  <IconButton aria-label="Eliminar" size="xs" variant="ghost" onClick={() => { setZonaToDelete(z); setOpenConfirmDeleteZona(true) }}>
                                    <FiTrash2 />
                                  </IconButton>
                                </HStack>
                              </Table.Cell>
                            </Table.Row>
                          ))}
                        </Table.Body>
                      </Table.Root>
                    </Box>

                    {(zonas ?? []).length === 0 && (
                      <Text color="gray.600" mt={3}>
                        No hay zonas aún. Crea la primera para definir su jornada.
                      </Text>
                    )}
                  </>
                )}
              </Panel>
            </Tabs.Content>

            <Tabs.Content value="servicios" display="flex" h="full" minH={0}>
              {isMobile ? (
                <Flex direction="column" gap={3} minH={0} flex="1" overflow="hidden">
                  <Tabs.Root value={mobilePane} variant="enclosed" size="sm">
                    <Tabs.List>
                      <Tabs.Trigger value="tipos" onClick={() => setMobilePane('tipos')}>Tipos</Tabs.Trigger>
                      <Tabs.Trigger value="opciones" onClick={() => servicioSel && setMobilePane('opciones')} disabled={!servicioSel}>Opciones</Tabs.Trigger>
                      <Tabs.Trigger value="reqs" onClick={() => opcionSel && setMobilePane('reqs')} disabled={!opcionSel}>Requerimientos</Tabs.Trigger>
                    </Tabs.List>
                  </Tabs.Root>

                  <Box flex="1" minH={0} overflow="hidden">
                    {mobilePane === 'tipos' && (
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
                            {[...(servicios ?? [])]
                              .sort((a: any, b: any) => (a.orden ?? 0) - (b.orden ?? 0) || a.nombre.localeCompare(b.nombre))
                              .map((s) => (
                                <Box
                                  key={s.id}
                                  px={3}
                                  py={2}
                                  borderRadius="lg"
                                  bg={servicioSel?.id === s.id ? "gray.100" : "transparent"}
                                  _hover={{ bg: "gray.50", cursor: "pointer" }}
                                  onClick={() => {
                                    setServicioSel(s)
                                    setOpcionSel(null)
                                    setMobilePane('opciones')
                                  }}
                                >
                                  <HStack justify="space-between" align="start">
                                    <VStack align="start" gap={1}>
                                      <HStack gap={2} flexWrap="wrap">
                                        <Text fontWeight="semibold">{s.nombre}</Text>
                                        <Badge size="sm" colorScheme={(s as any)?.activo ? "green" : "red"}>
                                          {(s as any)?.activo ? "Activo" : "Inactivo"}
                                        </Badge>
                                        {(s as any)?.orden != null && <Badge size="sm">#{(s as any).orden}</Badge>}
                                      </HStack>
                                      {(s as any)?.descripcion && (
                                        <Text fontSize="sm" color="gray.600">{(s as any).descripcion}</Text>
                                      )}
                                    </VStack>
                                    <HStack>
                                      <IconButton
                                        aria-label="Editar"
                                        size="xs"
                                        onClick={(e) => { e.stopPropagation(); setServicioSel(s); setOpenServicioModal(true) }}
                                        variant="ghost"
                                      >
                                        <FiEdit2 />
                                      </IconButton>
                                      <IconButton
                                        aria-label="Eliminar"
                                        size="xs"
                                        onClick={(e) => { e.stopPropagation(); setServicioDel(s); setOpenDeleteServicio(true) }}
                                        variant="ghost"
                                      >
                                        <FiTrash2 />
                                      </IconButton>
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
                    )}

                    {mobilePane === 'opciones' && (
                      <Panel
                        title={<Heading size="md">Opciones {servicioSel ? `· ${servicioSel.nombre}` : ""}</Heading>}
                        right={
                          <Button onClick={() => servicioSel && (setOpenOpcionModal(true), setOpcionSel(null))} disabled={!servicioSel}>
                            <HStack gap={2}><FiPlus /><span>Nueva opción</span></HStack>
                          </Button>
                        }
                      >
                        {!servicioSel ? (
                          <Text color="gray.600">Selecciona un servicio.</Text>
                        ) : loadingOpciones ? (
                          <Flex justify="center" py={8}><Spinner /></Flex>
                        ) : (
                          <VStack align="stretch" gap={2}>
                            {[...(opciones ?? [])]
                              .sort((a: any, b: any) => (a.orden ?? 0) - (b.orden ?? 0) || a.descripcion.localeCompare(b.descripcion))
                              .map((o) => (
                                <Box
                                  key={o.id}
                                  px={3} py={2} borderRadius="lg"
                                  bg={opcionSel?.id === o.id ? "gray.100" : "transparent"}
                                  _hover={{ bg: "gray.50", cursor: "pointer" }}
                                  onClick={() => {
                                    setOpcionSel(o)
                                    setMobilePane('reqs')
                                  }}
                                >
                                  <HStack justify="space-between" align="start">
                                    <VStack align="start" gap={0}>
                                      <HStack gap={2} flexWrap="wrap">
                                        <Text fontWeight="semibold">{o.descripcion}</Text>
                                        <Badge size="sm" colorScheme={o.activo ? "green" : "red"}>{o.activo ? "Activa" : "Inactiva"}</Badge>
                                        {(o as any)?.orden != null && <Badge size="sm">#{(o as any).orden}</Badge>}
                                      </HStack>
                                      <Text fontSize="sm" color="gray.600">{o.regla_precio || "—"}</Text>
                                    </VStack>

                                    <HStack>
                                      <IconButton aria-label="Editar" size="xs" variant="ghost"
                                        onClick={(e) => { e.stopPropagation(); setOpcionSel(o); setOpenOpcionModal(true) }}>
                                        <FiEdit2 />
                                      </IconButton>
                                      <IconButton aria-label="Eliminar" size="xs" variant="ghost"
                                        onClick={(e) => { e.stopPropagation(); setOpcionToDelete(o); setOpenConfirmDeleteOpcion(true) }}>
                                        <FiTrash2 />
                                      </IconButton>
                                    </HStack>
                                  </HStack>
                                </Box>
                              ))}
                            {(opciones ?? []).length === 0 && <Text color="gray.600">No hay opciones. Crea la primera.</Text>}
                          </VStack>
                        )}
                      </Panel>
                    )}

                    {mobilePane === 'reqs' && (
                      <Panel
                        title={<Heading size="md">Requerimientos {opcionSel ? `· ${opcionSel.descripcion}` : ""}</Heading>}
                        right={
                          <Button onClick={() => opcionSel && (setReqSel(null), setOpenReqModal(true))} disabled={!opcionSel}>
                            <HStack gap={2}><FiPlus /><span>Añadir req.</span></HStack>
                          </Button>
                        }
                      >
                        {!opcionSel ? (
                          <Text color="gray.600">Selecciona una opción.</Text>
                        ) : loadingReqsOpcion ? (
                          <Flex justify="center" py={8}><Spinner /></Flex>
                        ) : (
                          <>
                            <Box overflowX="auto">
                              <Table.Root minW="300px">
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
                                  {(requisitosOpcion ?? []).map((r) => (
                                    <Table.Row key={r.id}>
                                      <Table.Cell>{r.tipo_recurso}</Table.Cell>
                                      <Table.Cell textAlign="right">{r.cantidad}</Table.Cell>
                                      <Table.Cell textAlign="right">{r.duracion}</Table.Cell>
                                      <Table.Cell textAlign="right">{r.buffer}</Table.Cell>
                                      <Table.Cell>
                                        <HStack justify="end" gap={2}>
                                          <IconButton aria-label="Editar" size="xs" variant="ghost" onClick={() => { setReqSel(r as any); setOpenReqModal(true) }}>
                                            <FiEdit2 />
                                          </IconButton>
                                          <IconButton aria-label="Eliminar" size="xs" variant="ghost"
                                            onClick={() => { setReqToDelete(r as any); setOpenConfirmDeleteReq(true) }}>
                                            <FiTrash2 />
                                          </IconButton>
                                        </HStack>
                                      </Table.Cell>
                                    </Table.Row>
                                  ))}
                                </Table.Body>
                              </Table.Root>
                            </Box>
                            <Separator my={4} />
                            <Text fontSize="sm" color="gray.600">
                              <b>Duración total estimada:</b>{" "}
                              {Math.max(0, ...(requisitosOpcion ?? []).map(r => r.duracion + r.buffer))} min.
                            </Text>
                          </>
                        )}
                      </Panel>
                    )}
                  </Box>
                </Flex>
              ) : (
                <Flex
                  gap={{ base: 3, lg: 6 }}
                  direction={{ base: "column", lg: "row" }}
                  minH={0}
                  overflow="hidden"
                  flex="1"
                >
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
                        {[...(servicios ?? [])]
                          .sort((a: any, b: any) => (a.orden ?? 0) - (b.orden ?? 0) || a.nombre.localeCompare(b.nombre))
                          .map((s) => (
                            <Box
                              key={s.id}
                              px={3}
                              py={2}
                              borderRadius="lg"
                              bg={servicioSel?.id === s.id ? "gray.100" : "transparent"}
                              _hover={{ bg: "gray.50", cursor: "pointer" }}
                              onClick={() => { setServicioSel(s); setOpcionSel(null) }}
                            >
                              <HStack justify="space-between" align="start">
                                <VStack align="start" gap={1}>
                                  <HStack gap={2} flexWrap="wrap">
                                    <Text fontWeight="semibold">{s.nombre}</Text>
                                    <Badge size="sm" colorScheme={(s as any)?.activo ? "green" : "red"}>
                                      {(s as any)?.activo ? "Activo" : "Inactivo"}
                                    </Badge>
                                    {(s as any)?.orden != null && <Badge size="sm">#{(s as any).orden}</Badge>}
                                  </HStack>
                                  {(s as any)?.descripcion && (
                                    <Text fontSize="sm" color="gray.600">{(s as any).descripcion}</Text>
                                  )}
                                  {((s as any)?.fecha_inicio || (s as any)?.fecha_fin) && (
                                    <Text fontSize="xs" color="gray.600">
                                      Fechas: {dateYMD((s as any)?.fecha_inicio)} — {dateYMD((s as any)?.fecha_fin)}
                                    </Text>
                                  )}
                                  {(s as any)?.restricciones_cobertura && (
                                    <Text fontSize="xs" color="gray.600">Restricciones: {(s as any).restricciones_cobertura}</Text>
                                  )}
                                  {(s as any)?.condiciones_especiales && (
                                    <Text fontSize="xs" color="gray.600">Condiciones: {(s as any).condiciones_especiales}</Text>
                                  )}
                                </VStack>
                                <HStack>
                                  <IconButton
                                    aria-label="Editar"
                                    size="xs"
                                    onClick={(e) => { e.stopPropagation(); setServicioSel(s); setOpenServicioModal(true) }}
                                    variant="ghost"
                                  >
                                    <FiEdit2 />
                                  </IconButton>
                                  <IconButton
                                    aria-label="Eliminar"
                                    size="xs"
                                    onClick={(e) => { e.stopPropagation(); setServicioDel(s); setOpenDeleteServicio(true) }}
                                    variant="ghost"
                                  >
                                    <FiTrash2 />
                                  </IconButton>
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

                  <Panel
                    title={<Heading size="md">Opciones {servicioSel ? `· ${servicioSel.nombre}` : ""}</Heading>}
                    right={
                      <Button onClick={() => servicioSel && (setOpenOpcionModal(true), setOpcionSel(null))} disabled={!servicioSel}>
                        <HStack gap={2}><FiPlus /><span>Nueva opción</span></HStack>
                      </Button>
                    }
                  >
                    {!servicioSel ? (
                      <Text color="gray.600">Selecciona un servicio.</Text>
                    ) : loadingOpciones ? (
                      <Flex justify="center" py={8}><Spinner /></Flex>
                    ) : (
                      <VStack align="stretch" gap={2}>
                        {[...(opciones ?? [])]
                          .sort((a: any, b: any) => (a.orden ?? 0) - (b.orden ?? 0) || a.descripcion.localeCompare(b.descripcion))
                          .map((o) => (
                            <Box
                              key={o.id}
                              px={3} py={2} borderRadius="lg"
                              bg={opcionSel?.id === o.id ? "gray.100" : "transparent"}
                              _hover={{ bg: "gray.50", cursor: "pointer" }}
                              onClick={() => setOpcionSel(o)}
                            >
                              <HStack justify="space-between" align="start">
                                <VStack align="start" gap={0}>
                                  <HStack gap={2} flexWrap="wrap">
                                    <Text fontWeight="semibold">{o.descripcion}</Text>
                                    <Badge size="sm" colorScheme={o.activo ? "green" : "red"}>{o.activo ? "Activa" : "Inactiva"}</Badge>
                                    {(o as any)?.orden != null && <Badge size="sm">#{(o as any).orden}</Badge>}
                                  </HStack>
                                  <Text fontSize="sm" color="gray.600">{o.regla_precio || "—"}</Text>
                                  {Number((o as any)?.repetir_cada ?? 0) > 0 && (
                                    <Text fontSize="xs" color="gray.600">Repite: cada {(o as any).repetir_cada} día(s)</Text>
                                  )}
                                </VStack>

                                <HStack>
                                  <IconButton aria-label="Editar" size="xs" variant="ghost"
                                    onClick={(e) => { e.stopPropagation(); setOpcionSel(o); setOpenOpcionModal(true) }}>
                                    <FiEdit2 />
                                  </IconButton>
                                  <IconButton aria-label="Eliminar" size="xs" variant="ghost"
                                    onClick={(e) => { e.stopPropagation(); setOpcionToDelete(o); setOpenConfirmDeleteOpcion(true) }}>
                                    <FiTrash2 />
                                  </IconButton>
                                </HStack>
                              </HStack>
                            </Box>
                          ))}
                        {(opciones ?? []).length === 0 && <Text color="gray.600">No hay opciones. Crea la primera.</Text>}
                      </VStack>
                    )}
                  </Panel>

                  <Panel
                    title={<Heading size="md">Requerimientos {opcionSel ? `· ${opcionSel.descripcion}` : ""}</Heading>}
                    right={
                      <Button onClick={() => opcionSel && (setReqSel(null), setOpenReqModal(true))} disabled={!opcionSel}>
                        <HStack gap={2}><FiPlus /><span>Añadir req.</span></HStack>
                      </Button>
                    }
                  >
                    {!opcionSel ? (
                      <Text color="gray.600">Selecciona una opción.</Text>
                    ) : loadingReqsOpcion ? (
                      <Flex justify="center" py={8}><Spinner /></Flex>
                    ) : (
                      <>
                        <Box overflowX="auto">
                          <Table.Root minW="300px">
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
                              {(requisitosOpcion ?? []).map((r) => (
                                <Table.Row key={r.id}>
                                  <Table.Cell>{r.tipo_recurso}</Table.Cell>
                                  <Table.Cell textAlign="right">{r.cantidad}</Table.Cell>
                                  <Table.Cell textAlign="right">{r.duracion}</Table.Cell>
                                  <Table.Cell textAlign="right">{r.buffer}</Table.Cell>
                                  <Table.Cell>
                                    <HStack justify="end" gap={2}>
                                      <IconButton aria-label="Editar" size="xs" variant="ghost" onClick={() => { setReqSel(r as any); setOpenReqModal(true) }}>
                                        <FiEdit2 />
                                      </IconButton>
                                      <IconButton aria-label="Eliminar" size="xs" variant="ghost"
                                        onClick={() => { setReqToDelete(r as any); setOpenConfirmDeleteReq(true) }}>
                                        <FiTrash2 />
                                      </IconButton>
                                    </HStack>
                                  </Table.Cell>
                                </Table.Row>
                              ))}
                            </Table.Body>
                          </Table.Root>
                        </Box>
                        <Separator my={4} />
                        <Text fontSize="sm" color="gray.600">
                          <b>Duración total estimada:</b>{" "}
                          {Math.max(0, ...(requisitosOpcion ?? []).map(r => r.duracion + r.buffer))} min.
                        </Text>
                      </>
                    )}
                  </Panel>
                </Flex>
              )}
            </Tabs.Content>
          </Tabs.Root>
        </Box>
      </Container>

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

      {zonaFestivosSel && (
        <FestivosListModal
          isOpen={openFestivosList}
          onClose={() => setOpenFestivosList(false)}
          zona={zonaFestivosSel}
        />
      )}

      <ConfirmDialog
        open={openConfirmDeleteZona}
        title="Eliminar zona"
        message={`¿Seguro que quieres eliminar la zona «${zonaToDelete?.nombre ?? ""}»? Se eliminarán también sus festivos.`}
        confirmText="Eliminar"
        cancelText="Cancelar"
        onConfirm={() => {
          if (!zonaToDelete) return
          deleteZonaCascade.mutate(zonaToDelete.id, {
            onSettled: () => {
              setOpenConfirmDeleteZona(false)
              setZonaToDelete(null)
            },
          })
        }}
        onClose={() => {
          setOpenConfirmDeleteZona(false)
          setZonaToDelete(null)
        }}
      />

      {servicioSel && (
        <OpcionModal
          isOpen={openOpcionModal}
          onClose={() => setOpenOpcionModal(false)}
          servicioId={servicioSel.id}
          opcion={opcionSel}
          onSaved={() => { }}
        />
      )}

      <RequerimientoModal
        isOpen={openReqModal}
        onClose={() => setOpenReqModal(false)}
        opcionServicioId={opcionSel?.id ?? ""}
        req={reqSel}
        onSaved={() => {
          if (opcionSel?.id) qc.invalidateQueries({ queryKey: ["requisitos-opcion", opcionSel.id] })
        }}
      />

      <ConfirmDialog
        open={openConfirmDeleteOpcion}
        title="Eliminar opción"
        message={`¿Seguro que quieres eliminar la opción «${opcionToDelete?.descripcion ?? ""}»? Esta acción no se puede deshacer.`}
        confirmText="Eliminar"
        cancelText="Cancelar"
        onConfirm={() => {
          if (!opcionToDelete) return
          deleteOpcion.mutate(opcionToDelete.id, {
            onSettled: () => {
              setOpenConfirmDeleteOpcion(false)
              setOpcionToDelete(null)
            },
          })
        }}
        onClose={() => { setOpenConfirmDeleteOpcion(false); setOpcionToDelete(null) }}
      />

      <ConfirmDialog
        open={openConfirmDeleteReq}
        title="Eliminar requerimiento"
        message={`¿Seguro que quieres eliminar el requerimiento «${reqToDelete?.tipo_recurso ?? ""}»? Esta acción no se puede deshacer.`}
        confirmText="Eliminar"
        cancelText="Cancelar"
        onConfirm={() => {
          if (!reqToDelete) return
          deleteReqNew.mutate(reqToDelete.id, {
            onSettled: () => {
              setOpenConfirmDeleteReq(false)
              setReqToDelete(null)
            },
          })
        }}
        onClose={() => { setOpenConfirmDeleteReq(false); setReqToDelete(null) }}
      />

      <ConfirmDialog
        open={openDeleteServicio}
        title="Eliminar servicio"
        message={`¿Seguro que quieres eliminar el servicio «${servicioDel?.nombre ?? ""}»? Esta acción no se puede deshacer.`}
        confirmText="Eliminar"
        cancelText="Cancelar"
        onConfirm={() => { if (servicioDel) deleteServicio.mutate(servicioDel.id) }}
        onClose={() => setOpenDeleteServicio(false)}
      />
    </Flex>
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
  opcionServicioId,
  req,
  onSaved,
}: {
  isOpen: boolean
  onClose: () => void
  opcionServicioId: string
  req?: TipoServicioRecursoRead | null
  onSaved?: () => void
}) {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const { data: recursos, isLoading: loadingRecursos } = useQuery({
    queryKey: ["recursos-all"],
    enabled: isOpen,
    queryFn: async () => {
      if ((RecursosService as any)?.recursosListarRecursos) {
        return await (RecursosService as any).recursosListarRecursos()
      }
      const res = await fetch(`${baseUrl}/recursos/`, { credentials: cred as RequestCredentials })
      if (!res.ok) throw new Error(await res.text())
      return await res.json()
    },
    staleTime: 60_000,
  })

  const tiposRecurso = useMemo(() => {
    const arr = Array.isArray(recursos) ? recursos : []
    const tipos = Array.from(
      new Set(
        arr
          .map((r: any) => r.tipo ?? r.tipo_recurso ?? r.clase ?? r.category)
          .filter(Boolean)
      )
    ).sort()
    if (req?.tipo_recurso && !tipos.includes(req.tipo_recurso)) {
      tipos.unshift(req.tipo_recurso)
    }
    return tipos
  }, [recursos, req?.tipo_recurso])

  const methods = useForm<{ tipo_recurso: string; cantidad: number; duracion: number; buffer: number }>({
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

  const onSubmit = async (values: ReqForm) => {
    try {
      const payload = {
        opcion_servicio_id: opcionServicioId,
        tipo_recurso: values.tipo_recurso,
        cantidad: Number(values.cantidad),
        duracion: Number(values.duracion),
        buffer: Number(values.buffer),
      }

      if (req?.id) {
        await RequisitosOpcionService.requisitosOpcionActualizarRequisito(req.id, payload as any)
        showSuccessToast("Requerimiento actualizado")
      } else {
        await RequisitosOpcionService.requisitosOpcionCrearRequisito(payload as any)
        showSuccessToast("Requerimiento creado")
      }

      qc.invalidateQueries({ queryKey: ["requisitos-opcion", opcionServicioId] })
      onSaved?.()
      onClose()
    } catch (err: any) {
      showErrorToast(err?.message || "No se pudo guardar el requerimiento")
    }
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
                  {loadingRecursos ? (
                    <HStack gap={2}><Spinner size="sm" /><Text fontSize="sm">Cargando tipos...</Text></HStack>
                  ) : (
                    <Box minW="240px">
                      <NativeSelect.Root size="md">
                        <NativeSelect.Field {...register("tipo_recurso", { required: "Requerido" })} aria-required>
                          <option value="">Selecciona un tipo</option>
                          {(tiposRecurso ?? []).map((t: string) => (
                            <option key={t} value={t}>{t}</option>
                          ))}
                        </NativeSelect.Field>
                        <NativeSelect.Indicator />
                      </NativeSelect.Root>
                      {(!tiposRecurso || tiposRecurso.length === 0) && (
                        <Text mt={1} fontSize="xs" color="fg.muted">No hay tipos de recurso definidos aún.</Text>
                      )}
                    </Box>
                  )}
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
              <Button type="submit" loading={isSubmitting}>{req ? "Guardar" : "Crear"}</Button>
            </DialogFooter>
          </form>
        </FormProvider>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

