import { useEffect, useMemo, useState } from "react"
import { Controller, FormProvider, useForm } from "react-hook-form"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Button,
  DialogTitle,
  Flex,
  Input,
  Spinner,
  Text,
  VStack,
} from "@chakra-ui/react"

import {
  AsignacionesService,
  ServiciosService,
  ZonasGeograficasService,
  DisponibilidadService,
  EstadoConfirmacion,
  EstadoValidacion,
} from "@/client"
import useCustomToast from "@/hooks/useCustomToast"

// UI helpers (como en AddUser)
import {
  DialogBody,
  DialogCloseTrigger,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogRoot,
} from "@/components/ui/dialog"
import { Field } from "@/components/ui/field"
import { Checkbox } from "@/components/ui/checkbox"
import { ComboBox } from "@/components/ui/combobox"

type FormValues = {
  zona_id: string
  tipo_servicio_id: string
  fecha: string        // YYYY-MM-DD
  hora_inicio: string  // HH:mm
  duracion_total: number
  estado_confirmacion: EstadoConfirmacion | string
  estado_validacion: EstadoValidacion | string
  forzar?: boolean
}

type Props = {
  isOpen: boolean
  onClose: () => void
  asignacionId?: string
  initialDate?: string
  initialTime?: string
  initialZonaId?: string
  initialTipoServicioId?: string
  onSuccess?: () => void
}

export default function AssignmentModal({
  isOpen,
  onClose,
  asignacionId,
  initialDate,
  initialTime,
  initialZonaId,
  initialTipoServicioId,
  onSuccess,
}: Props) {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const isEdit = Boolean(asignacionId)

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

  // Asignación en edición
  const { data: asignacion, isLoading: loadingAsignacion } = useQuery({
    queryKey: ["asignacion", asignacionId],
    queryFn: () => AsignacionesService.asignacionesObtenerAsignacion(asignacionId!),
    enabled: isEdit,
  })

  const methods = useForm<FormValues>({
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      zona_id: initialZonaId ?? "",
      tipo_servicio_id: initialTipoServicioId ?? "",
      fecha: initialDate ?? "",
      hora_inicio: initialTime ?? "",
      duracion_total: 60,
      estado_confirmacion: "pendiente",
      estado_validacion: "valido",
      forzar: false,
    },
  })

  const {
    control,
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors, isValid, isSubmitting },
  } = methods

  // Precarga en edición
  useEffect(() => {
    if (!asignacion) return
    reset({
      zona_id: String(asignacion.zona_id),
      tipo_servicio_id: String(asignacion.tipo_servicio_id),
      fecha: String(asignacion.fecha),
      hora_inicio: String(asignacion.hora_inicio).slice(0, 5),
      duracion_total: asignacion.duracion_total,
      estado_confirmacion: String(asignacion.estado_confirmacion).toLowerCase(),
      estado_validacion: String(asignacion.estado_validacion).toLowerCase(),
      forzar: false,
    })
  }, [asignacion, reset])

  // ====== HORAS DISPONIBLES (endpoint /disponibilidad) ======
  const [loadingHoras, setLoadingHoras] = useState(false)
  const [horaOptions, setHoraOptions] = useState<{ id: string; descripcion: string }[]>([
    { id: "", descripcion: "Selecciona una hora" },
  ])

  const zonaId = watch("zona_id")
  const tipoServicioId = watch("tipo_servicio_id")
  const fechaSel = watch("fecha")

  useEffect(() => {
    // si falta info clave, deja solo placeholder (no borres hora si venía preseleccionada)
    if (!zonaId || !tipoServicioId || !fechaSel) {
      setHoraOptions([{ id: "", descripcion: "Selecciona una hora" }])
      return
    }

    let cancel = false
    ;(async () => {
      setLoadingHoras(true)
      try {
        // Nombre puede variar según el SDK generado
        const method =
          (DisponibilidadService as any).disponibilidadConsultarDisponibilidad ??
          (DisponibilidadService as any).consultarDisponibilidad

        // ⚠️ Tres argumentos separados, no un objeto
        const res = await method(zonaId, tipoServicioId, fechaSel)

        const optionsFromApi =
          (res?.disponibilidad ?? []).map((b: any) => ({
            id: String(b.hora_inicio), // "HH:mm"
            descripcion: b.estado === "advertencia" ? `${b.hora_inicio} (advertencia)` : b.hora_inicio,
          })) as { id: string; descripcion: string }[]

        // Mantén la hora actual si existe pero ya no está en la lista
        const current = methods.getValues("hora_inicio")
        if (current && current !== "" && !optionsFromApi.some(o => o.id === current)) {
          optionsFromApi.unshift({ id: current, descripcion: `${current} (actual)` })
        }

        const finalOptions = [{ id: "", descripcion: "Selecciona una hora" }, ...optionsFromApi]
        if (!cancel) setHoraOptions(finalOptions)
      } catch {
        if (!cancel) setHoraOptions([{ id: "", descripcion: "Selecciona una hora" }])
      } finally {
        if (!cancel) setLoadingHoras(false)
      }
    })()

    return () => { cancel = true }
  }, [zonaId, tipoServicioId, fechaSel]) // ⬅️ NO incluimos hora en deps

  // ====== FIN HORAS DISPONIBLES ======

  // Opciones catálogos (con placeholder)
  const zonaOptions = useMemo(
    () => [{ id: "", descripcion: "Selecciona una zona" }, ...(zonas ?? []).map((z: any) => ({ id: String(z.id), descripcion: z.nombre }))],
    [zonas]
  )
  const servicioOptions = useMemo(
    () => [{ id: "", descripcion: "Selecciona un servicio" }, ...(servicios ?? []).map((s: any) => ({ id: String(s.id), descripcion: s.nombre }))],
    [servicios]
  )

  const invalidate = () => qc.invalidateQueries({ queryKey: ["asignaciones"] })
  const onDone = () => {
    invalidate()
    onSuccess?.()
    onClose()
  }

  const createMutation = useMutation({
    mutationFn: (data: FormValues) =>
      AsignacionesService.asignacionesCrearAsignacion(
        {
          zona_id: data.zona_id as any,
          tipo_servicio_id: data.tipo_servicio_id as any,
          fecha: data.fecha as any,
          hora_inicio: (data.hora_inicio + ":00") as any, // "HH:mm"
          duracion_total: data.duracion_total,
          estado_validacion: data.estado_validacion as any,
          estado_confirmacion: data.estado_confirmacion as any,
        },
        !!data.forzar
      ),
    onSuccess: () => {
      showSuccessToast("Asignación creada")
      reset()
      onDone()
    },
    onError: () => showErrorToast("Error creando la asignación"),
  })

  const updateMutation = useMutation({
    mutationFn: (data: FormValues) =>
      AsignacionesService.asignacionesActualizarAsignacion(asignacionId!, {
        zona_id: data.zona_id as any,
        tipo_servicio_id: data.tipo_servicio_id as any,
        fecha: data.fecha as any,
        hora_inicio: (data.hora_inicio + ":00") as any,
        duracion_total: data.duracion_total,
        estado_validacion: data.estado_validacion as any,
        estado_confirmacion: data.estado_confirmacion as any,
      }),
    onSuccess: () => {
      showSuccessToast("Asignación actualizada")
      onDone()
    },
    onError: () => showErrorToast("Error actualizando la asignación"),
  })

  const onSubmit = (values: FormValues) => {
    if (isEdit) return updateMutation.mutate(values)
    return createMutation.mutate(values)
  }

  // Validación extra para impedir guardar el placeholder vacío en hora
  register("hora_inicio", {
    validate: (v) => (v && v !== "") || "Selecciona una hora",
  })

  return (
    <DialogRoot
      size={{ base: "xs", md: "md" }}
      placement="center"
      open={isOpen}
      onOpenChange={({ open }) => !open && onClose()}
    >
      <DialogContent>
        <FormProvider {...methods}>
          <form onSubmit={handleSubmit(onSubmit)}>
            <DialogHeader>
              <DialogTitle>{isEdit ? "Editar asignación" : "Nueva asignación"}</DialogTitle>
            </DialogHeader>

            <DialogBody>
              <Text mb={4}>
                {isEdit
                  ? "Modifica los datos de la asignación."
                  : "Completa la información para crear una nueva asignación."}
              </Text>

              {loadingAsignacion && isEdit ? (
                <Flex justify="center" py={4}><Spinner /></Flex>
              ) : (
                <VStack gap={4} align="stretch">
                  <Field required label="Zona" invalid={!!errors.zona_id} errorText={errors.zona_id?.message as any}>
                    {loadingZonas ? (
                      <Flex justify="center"><Spinner /></Flex>
                    ) : (
                      <ComboBox name="zona_id" label="" options={zonaOptions} isRequired />
                    )}
                  </Field>

                  <Field required label="Tipo de servicio" invalid={!!errors.tipo_servicio_id} errorText={errors.tipo_servicio_id?.message as any}>
                    {loadingServicios ? (
                      <Flex justify="center"><Spinner /></Flex>
                    ) : (
                      <ComboBox name="tipo_servicio_id" label="" options={servicioOptions} isRequired />
                    )}
                  </Field>

                  <Flex gap={3} wrap="wrap">
                    <Field required label="Fecha" invalid={!!errors.fecha} errorText={errors.fecha?.message}>
                      <Input
                        type="date"
                        {...register("fecha", { required: "La fecha es obligatoria" })}
                      />
                    </Field>

                    <Field required label="Hora" invalid={!!errors.hora_inicio} errorText={errors.hora_inicio?.message}>
                      {loadingHoras ? (
                        <Flex justify="center"><Spinner /></Flex>
                      ) : (
                        <ComboBox
                          name="hora_inicio"
                          label=""
                          options={horaOptions} // con placeholder y "(actual)" si aplica
                          isRequired
                        />
                      )}
                    </Field>

                    <Field required label="Duración (min)" invalid={!!errors.duracion_total} errorText={errors.duracion_total?.message}>
                      <Input
                        type="number"
                        min={15}
                        step={15}
                        {...register("duracion_total", {
                          required: "La duración es obligatoria",
                          valueAsNumber: true,
                          min: { value: 15, message: "Mínimo 15 minutos" },
                        })}
                      />
                    </Field>
                  </Flex>

                  <Flex gap={3} wrap="wrap">
                    <Field label="Estado de confirmación">
                      <select
                        {...register("estado_confirmacion")}
                        style={{ width: "100%", padding: 8, borderRadius: 6 }}
                      >
                        <option value="pendiente">pendiente</option>
                        <option value="confirmado">confirmado</option>
                        <option value="realizado">realizado</option>
                      </select>
                    </Field>

                    <Field label="Validación">
                      <select
                        {...register("estado_validacion")}
                        style={{ width: "100%", padding: 8, borderRadius: 6 }}
                      >
                        <option value="valido">valido</option>
                        <option value="advertencia">advertencia</option>
                        <option value="conflicto">conflicto</option>
                      </select>
                    </Field>
                  </Flex>

                  {!isEdit && (
                    <Controller
                      control={control}
                      name="forzar"
                      render={({ field }) => (
                        <Field>
                          <Checkbox
                            checked={!!field.value}
                            onCheckedChange={({ checked }) => field.onChange(checked)}
                          >
                            Forzar asignación (permitir advertencia/conflicto)
                          </Checkbox>
                        </Field>
                      )}
                    />
                  )}
                </VStack>
              )}
            </DialogBody>

            <DialogFooter gap={2}>
              <Button
                variant="subtle"
                colorPalette="gray"
                type="button"
                onClick={onClose}
                disabled={isSubmitting}
              >
                Cancelar
              </Button>
              <Button
                variant="solid"
                type="submit"
                disabled={!isValid}
                loading={isSubmitting}
              >
                {isEdit ? "Guardar cambios" : "Crear"}
              </Button>
            </DialogFooter>
          </form>
        </FormProvider>

        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}
