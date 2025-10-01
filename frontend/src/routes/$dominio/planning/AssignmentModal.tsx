import { useEffect, useMemo, useState } from "react"
import { Controller, FormProvider, useForm } from "react-hook-form"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Box,
  Button,
  DialogTitle,
  Flex,
  Input,
  Spinner,
  Text,
  VStack,
  Tag,
} from "@chakra-ui/react"

import {
  AsignacionesService,
  ServiciosService,
  OpcionesServicioService,
  ZonasGeograficasService,
  EstadoConfirmacion,
  EstadoValidacion,
  OpenAPI,
} from "@/client"
import useCustomToast from "@/hooks/useCustomToast"

// UI helpers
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
  opcion_servicio_id?: string | null
  fecha: string        // YYYY-MM-DD
  hora_inicio: string  // HH:mm
  duracion_total: number
  estado_confirmacion: EstadoConfirmacion | string
  estado_validacion: EstadoValidacion | string
  forzar?: boolean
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

type Props = {
  isOpen: boolean
  onClose: () => void
  asignacionId?: string
  initialDate?: string
  initialTime?: string
  initialZonaId?: string
  initialTipoServicioId?: string
  onSuccess?: () => void
  orderId?: string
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
  orderId,
}: Props) {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const isEdit = Boolean(asignacionId)
  const creatingWithoutOrder = !isEdit && !orderId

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

  const effectiveOrderId = useMemo(
    () => orderId ?? (asignacion ? String(asignacion.orden_id) : undefined),
    [orderId, asignacion]
  )

  const methods = useForm<FormValues>({
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      zona_id: initialZonaId ?? "",
      tipo_servicio_id: initialTipoServicioId ?? "",
      opcion_servicio_id: "",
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
    formState: { errors, isValid, isSubmitting },
  } = methods

  // Precarga en edición
  useEffect(() => {
    if (!asignacion) return
    const optId = asignacion?.opcion_servicio_id ? String(asignacion.opcion_servicio_id) : ""
    reset({
      zona_id: String(asignacion.zona_id),
      tipo_servicio_id: String(asignacion.tipo_servicio_id),
      opcion_servicio_id: optId,
      fecha: String(asignacion.fecha),
      hora_inicio: String(asignacion.hora_inicio).slice(0, 5),
      duracion_total: asignacion.duracion_total,
      estado_confirmacion: String(asignacion.estado_confirmacion).toLowerCase(),
      estado_validacion: String(asignacion.estado_validacion).toLowerCase(),
      forzar: false,
    })
    setPendingOpcionId(optId)
  }, [asignacion, reset])

  // ====== HORAS DISPONIBLES (endpoint /disponibilidad) ======
  const [loadingHoras, setLoadingHoras] = useState(false)
  const [horaOptions, setHoraOptions] = useState<{ id: string; descripcion: string }[]>([
    { id: "", descripcion: "Selecciona una hora" },
  ])

  const zonaId = watch("zona_id")
  const tipoServicioId = watch("tipo_servicio_id")
  const fechaSel = watch("fecha")

  // ---------- NUEVO: festivos & jornadas no hábiles ----------
  const zonaActual = useMemo(
    () => (zonas ?? []).find((z: any) => String(z.id) === String(zonaId)),
    [zonas, zonaId]
  )

  const { data: festivosZona } = useQuery({
    queryKey: ["festivos-zona", zonaId],
    enabled: Boolean(zonaId),
    queryFn: async () => {
      const base = (OpenAPI as any)?.BASE || ""
      const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"
      const url = `${String(base).replace(/\/$/, "")}/festivos/?zona_id=${zonaId}`
      const resp = await fetch(url, { credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      return (await resp.json()) as Festivo[]
    },
    staleTime: 60_000,
  })

  const esDiaFestivoSeleccionado = useMemo(() => {
    if (!fechaSel || !festivosZona) return false
    const d = new Date(`${fechaSel}T00:00:00`)
    const day = d.getDate()
    const month = d.getMonth() + 1
    return (festivosZona ?? []).some((f) => {
      if (f.recurrente) return Number(f.dia) === day && Number(f.mes) === month
      return f.fecha === fechaSel
    })
  }, [fechaSel, festivosZona])

  const isZonaCerrada = useMemo(() => {
    if (!zonaActual || !fechaSel) return false
    const d = new Date(`${fechaSel}T00:00:00`)
    const dow = d.getDay() // 0=domingo ... 6=sábado
    const sabadoHabil = (zonaActual as any)?.sabado_habil ?? false
    const domingoHabil = (zonaActual as any)?.domingo_habil ?? false
    const festivoHabil = (zonaActual as any)?.festivo_habil ?? false

    if (dow === 6 && !sabadoHabil) return true
    if (dow === 0 && !domingoHabil) return true
    if (esDiaFestivoSeleccionado && !festivoHabil) return true
    return false
  }, [zonaActual, fechaSel, esDiaFestivoSeleccionado])
  // -----------------------------------------------------------
  /* === RECURRENCIA (ayuda visual) === */
  const tipoServicioIdValue = watch("tipo_servicio_id")

  const servicioActual = useMemo(
    () => (servicios ?? []).find((s: any) => String(s.id) === String(tipoServicioIdValue)),
    [servicios, tipoServicioIdValue]
  )

  // catálogo de opciones del servicio seleccionado
  const opcionServicioId = watch("opcion_servicio_id")
  const [opcionesServicio, setOpcionesServicio] = useState<any[]>([])
  const [loadingOpciones, setLoadingOpciones] = useState(false)
  const [pendingOpcionId, setPendingOpcionId] = useState<string>("")

  useEffect(() => {
    let cancel = false
    setOpcionesServicio([])
    // si no hay servicio, limpia la opción
    if (!tipoServicioId) {
      methods.setValue("opcion_servicio_id", "")
      return
    }
    (async () => {
      setLoadingOpciones(true)
      try {
        const data = await OpcionesServicioService.opcionesServicioListarOpcionesPorServicio(tipoServicioId)
        if (cancel) return
        const fetched = Array.isArray(data) ? data : []
        // si la opción actual ya no existe en el nuevo catálogo, límpiala
        const currentOpt = methods.getValues("opcion_servicio_id") || pendingOpcionId || ""
        const exists = currentOpt
          ? fetched.some((o: any) => String(o.id) === String(currentOpt))
          : false

        let finalList = fetched
        if (currentOpt && !exists) {
          finalList = [
            {
              id: currentOpt,
              descripcion: "Opción asignada (no listada / inactiva)",
              servicio_id: tipoServicioId,
            },
            ...fetched,
          ]
        }
        setOpcionesServicio(finalList)
        // Si había pendingOpcionId y no se había colocado aún, colócalo
        if (pendingOpcionId && !methods.getValues("opcion_servicio_id")) {
          methods.setValue("opcion_servicio_id", pendingOpcionId)
        }

        // Si cambia de servicio y la opción actual no existe en el nuevo catálogo y tampoco es la “inyectada”, límpiala
        if (!currentOpt && fetched.length === 0) {
          methods.setValue("opcion_servicio_id", "")
        }
      } catch (e) {
        if (!cancel) {
          setOpcionesServicio([])
        }
      } finally {
        if (!cancel) setLoadingOpciones(false)
      }
    })()
    return () => { cancel = true }
  }, [tipoServicioId, methods, pendingOpcionId])



  const repetirCadaDias = useMemo(() => {
    const v = Number((servicioActual as any)?.repetir_cada ?? 0)
    return Number.isFinite(v) ? v : 0
  }, [servicioActual])

  const fechaFinCatalogo = useMemo(() => {
    const f = (servicioActual as any)?.fecha_fin
    // viene YYYY-MM-DD del backend; devolvemos tal cual para pintar
    return f ? String(f) : null
  }, [servicioActual])

  // Utilidades pequeñas para la ayuda
  const addDays = (isoYMD: string, days: number) => {
    const d = new Date(`${isoYMD}T00:00:00`)
    d.setDate(d.getDate() + days)
    return d
  }
  const addYears = (isoYMD: string, years: number) => {
    const d = new Date(`${isoYMD}T00:00:00`)
    d.setFullYear(d.getFullYear() + years)
    return d
  }
  const fmtES = (d: Date) =>
    `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}/${d.getFullYear()}`

  // Texto compacto bajo el selector de servicio
  const servicioRepText = (s: any) => {
    if (!s) return ""
    // Acepta varias convenciones del catálogo
    const rep =
      Number(s?.repite_cada ?? s?.repetir_cada ?? s?.cada_dias ?? 0) || 0

    // Si no hay repetición, no mostramos nada
    if (rep <= 0) return ""

    const fin = s?.fecha_fin ?? s?.fecha_fin_servicio ?? null
    const base = `Repite: cada ${rep} día(s)`
    return fin
      ? `${base} · se expandirá hasta el ${fmtES(new Date(`${String(fin).slice(0, 10)}T00:00:00`))}`
      : base
  }

  // Con base en la fecha elegida, calculamos el horizonte “como mucho”
  const fechaBase = watch("fecha") || ""
  const textoAyudaRecurrencia = useMemo(() => {
    if (!repetirCadaDias || !fechaBase) return null

    // Lógica alineada con el back:
    // exclusive_end = min(base + 1 año, fecha_fin + 1 día si existe)
    const end1yExclusive = addYears(fechaBase, 1) // exclusivo
    const endCatExclusive = fechaFinCatalogo ? addDays(fechaFinCatalogo, 1) : null

    const exclusiveEnd = endCatExclusive
      ? (endCatExclusive < end1yExclusive ? endCatExclusive : end1yExclusive)
      : end1yExclusive

    // Mostramos un “como mucho hasta …” (exclusiveEnd - 1 día)
    const inclusiveHorizon = addDays(
      `${exclusiveEnd.getFullYear()}-${String(exclusiveEnd.getMonth() + 1).padStart(2, "0")}-${String(exclusiveEnd.getDate()).padStart(2, "0")}`,
      -1
    )

    // Mensaje principal
    let msg = `Este servicio se repetirá automáticamente cada ${repetirCadaDias} días, como mucho hasta el ${fmtES(inclusiveHorizon)}`
    if (fechaFinCatalogo) {
      msg += ` (y nunca más allá de la Fecha fin del servicio: ${fmtES(new Date(`${fechaFinCatalogo}T00:00:00`))}).`
    } else {
      msg += ` (1 año vista).`
    }

    return { msg }
  }, [repetirCadaDias, fechaBase, fechaFinCatalogo])


  useEffect(() => {
    // Condición mínima: zona + fecha + (tipo_servicio o orderId)
    if (!zonaId || !fechaSel || (!tipoServicioId && !effectiveOrderId)) {
      setHoraOptions([{ id: "", descripcion: "Selecciona una hora" }])
      return
    }

    // No consultar si la zona está cerrada
    if (isZonaCerrada) {
      setHoraOptions([{ id: "", descripcion: "Zona cerrada en la fecha seleccionada" }])
      return
    }

    let cancel = false
      ; (async () => {
        setLoadingHoras(true)
        try {
          // Llamada manual para evitar problemas de serialización del SDK
          const base: string = (OpenAPI as any)?.BASE || ""
          const endpoint = `${base.replace(/\/$/, "")}/disponibilidad/`

          const params = new URLSearchParams()
          params.set("zona_id", zonaId)
          params.set("fecha", fechaSel)
          if (tipoServicioId) params.set("tipo_servicio_id", tipoServicioId)
          const optId = methods.getValues("opcion_servicio_id")
          if (optId) params.set("opcion_servicio_id", String(optId))
          if (effectiveOrderId) params.set("orden_id", String(effectiveOrderId)) // ← antes del fetch


          const res = await fetch(`${endpoint}?${params.toString()}`, {
            credentials: (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin",
          })
          if (effectiveOrderId) params.set("orden_id", effectiveOrderId)

          const ct = res.headers.get("content-type") || ""
          const bodyText = await res.text().catch(() => "")
          if (!res.ok) throw new Error(bodyText || `Error ${res.status}`)
          if (!ct.includes("application/json")) throw new Error("Respuesta no JSON")

          const data = JSON.parse(bodyText)

          const toHHmm = (t: any) => (typeof t === "string" ? t.slice(0, 5) : String(t).slice(0, 5))
          const slots =
            Array.isArray(data?.slots)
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

          let optionsFromApi = (slots as any[]).map((b: any) => ({
            id: String(b.hora_inicio),
            descripcion: b.estado === "advertencia" ? `${b.hora_inicio} (advertencia)` : b.hora_inicio,
          })) as { id: string; descripcion: string }[]

          // Mantén la hora actual si existe pero ya no está en la lista
          const current = methods.getValues("hora_inicio")
          if (current && current !== "" && !optionsFromApi.some((o) => o.id === current)) {
            optionsFromApi = [{ id: current, descripcion: `${current} (actual)` }, ...optionsFromApi]
          }

          const finalOptions = [{ id: "", descripcion: "Selecciona una hora" }, ...optionsFromApi]
          if (!cancel) setHoraOptions(finalOptions)
        } catch {
          if (!cancel) setHoraOptions([{ id: "", descripcion: "Selecciona una hora" }])
        } finally {
          if (!cancel) setLoadingHoras(false)
        }
      })()

    return () => {
      cancel = true
    }
  }, [zonaId, tipoServicioId, fechaSel, effectiveOrderId, isZonaCerrada, methods, opcionServicioId])
  // ====== FIN HORAS DISPONIBLES ======

  // Opciones catálogos (con placeholder)
  // solo servicios activos, pero si el actual (edición) es inactivo lo incluimos marcado.
  const servicioOptions = useMemo(() => {
    const activos = (servicios ?? []).filter((s: any) => (s as any)?.activo !== false)
    const base = activos.map((s: any) => ({ id: String(s.id), descripcion: s.nombre }))

    const currentId = methods.getValues("tipo_servicio_id")
    const currentExists = base.some((o) => o.id === String(currentId))
    if (currentId && !currentExists) {
      const sOrig = (servicios ?? []).find((s: any) => String(s.id) === String(currentId))
      if (sOrig) {
        base.unshift({
          id: String(sOrig.id),
          descripcion: `${sOrig.nombre} (inactivo)`,
        })
      }
    }
    return [{ id: "", descripcion: "Selecciona un servicio" }, ...base]
  }, [servicios, methods])

  const zonaOptions = useMemo(
    () => [{ id: "", descripcion: "Selecciona una zona" }, ...(zonas ?? []).map((z: any) => ({ id: String(z.id), descripcion: z.nombre }))],
    [zonas]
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
          orden_id: effectiveOrderId as any, // si viene, asignación ligada a orden
          zona_id: data.zona_id as any,
          tipo_servicio_id: data.tipo_servicio_id as any,
          opcion_servicio_id: (data.opcion_servicio_id || null) as any,
          fecha: data.fecha as any,
          hora_inicio: (data.hora_inicio + ":00") as any, // "HH:mm"
          duracion_total: data.duracion_total,
          estado_validacion: data.estado_validacion as any,
          estado_confirmacion: data.estado_confirmacion as any,
        },
        !!data.forzar
      ),
    onSuccess: () => {
      if (repetirCadaDias > 0) {
        showSuccessToast("Asignación creada. Repeticiones generadas automáticamente según conf. servicio.")
      } else {
        showSuccessToast("Asignación creada")
      }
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
        opcion_servicio_id: (data.opcion_servicio_id || null) as any,
        fecha: data.fecha as any,
        hora_inicio: (data.hora_inicio + ":00") as any,
        duracion_total: data.duracion_total,
        estado_validacion: data.estado_validacion as any,
        estado_confirmacion: data.estado_confirmacion as any,
        orden_id: effectiveOrderId as any, // si viene, mantenla ligada a esa orden
      }),
    onSuccess: () => {
      showSuccessToast("Asignación actualizada")
      onDone()
    },
    onError: () => showErrorToast("Error actualizando la asignación"),
  })

  const onSubmit = (values: FormValues) => {
    if (isEdit) return updateMutation.mutate(values)
    if (!orderId) {
      showErrorToast("Esta asignación debe estar ligada a una orden. Abre desde el detalle de la orden.")
      return
    }
    return createMutation.mutate(values)
  }

  // Modal de progreso: abierto mientras alguna mutación esté pendiente
  const isMutating = createMutation.isPending || updateMutation.isPending


  // Validación extra para impedir guardar el placeholder vacío en hora
  register("hora_inicio", {
    validate: (v) => (v && v !== "") || "Selecciona una hora",
  })

  return (
    <>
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
                <Flex direction="column" gap={2}>
                  <DialogTitle>{isEdit ? "Editar asignación" : "Nueva asignación"}</DialogTitle>
                  {effectiveOrderId && (
                    <Tag.Root variant="subtle" size="sm" colorPalette="blue">
                      <Tag.Label>Orden #{String(effectiveOrderId).slice(-6)}</Tag.Label>
                    </Tag.Root>
                  )}
                </Flex>
              </DialogHeader>

              <DialogBody>
                <Text mb={4}>
                  {isEdit
                    ? "Modifica los datos de la asignación."
                    : "Completa la información para crear una nueva asignación."}
                </Text>
                {!isEdit && !orderId && (
                  <Text mb={3} fontSize="sm" color="red.600">
                    Esta instalación debe estar ligada a una orden. Abre esta modal desde el detalle de la orden.
                  </Text>
                )}

                {/* Aviso si la zona está cerrada en esa fecha */}
                {Boolean(zonaId && fechaSel) && isZonaCerrada && (
                  <Box p={3} mb={4} border="1px solid var(--chakra-colors-yellow-200)" bg="yellow.50" borderRadius="lg">
                    <Text fontWeight="semibold">
                      La zona <b>{(zonaActual as any)?.nombre ?? zonaId}</b> está cerrada el {fechaSel}.
                    </Text>
                    <Text fontSize="sm" color="gray.700">
                      Cambia la fecha o selecciona otra zona para ver horas disponibles.
                    </Text>
                  </Box>
                )}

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

                    <Field
                      label={`Tipo de servicio${orderId ? " (opcional si re-agendas)" : ""}`}
                      invalid={!!errors.tipo_servicio_id}
                      errorText={errors.tipo_servicio_id?.message as any}
                    >
                      {loadingServicios ? (
                        <Flex justify="center"><Spinner /></Flex>
                      ) : (
                        <>
                          <ComboBox
                            name="tipo_servicio_id"
                            label=""
                            options={servicioOptions}
                            isRequired={!orderId}
                          />
                          {/* Mensaje dinámico: aparece solo si hay repetición en el servicio */}
                          {servicioActual && servicioRepText(servicioActual) && (
                            <Text fontSize="xs" color="fg.muted" mt={1}>
                              {servicioRepText(servicioActual)}
                            </Text>
                          )}
                        </>
                      )}
                    </Field>
                    {/* Opción del servicio (si el servicio tiene opciones) */}
                    {(opcionesServicio ?? []).length > 0 && (
                      <Field label="Opción / tramo (si aplica)">
                        {loadingOpciones ? (
                          <Flex justify="center"><Spinner /></Flex>
                        ) : (
                          <select
                            {...register("opcion_servicio_id")}
                            style={{ width: "100%", padding: 8, borderRadius: 6 }}
                          >
                            <option value="">— Seleccionar opción/tramo —</option>
                            {opcionesServicio.map((o: any) => (
                              <option key={o.id} value={o.id}>
                                {o.descripcion ?? o.nombre ?? o.id}
                                {o?.activo === false ? " · (inactiva)" : ""}
                              </option>
                            ))}
                          </select>
                        )}
                        {/* Info de recurrencia por opción (si aporta) */}
                        {(() => {
                          const o = (opcionesServicio ?? []).find((x: any) => String(x.id) === String(opcionServicioId))
                          const rep = Number(o?.repetir_cada ?? 0) || 0
                          return rep > 0 ? (
                            <Text fontSize="xs" color="fg.muted" mt={1}>
                              Repite (opción): cada {rep} día(s)
                            </Text>
                          ) : null
                        })()}
                      </Field>
                    )}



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
                    {/* Ayuda de recurrencia (debajo de Fecha/Hora/Duración) */}
                    {textoAyudaRecurrencia && (
                      <Box mt={-1}>
                        <Text fontSize="xs" color="fg.muted">
                          {textoAyudaRecurrencia.msg}
                        </Text>
                      </Box>
                    )}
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

                      {/* <Field label="Validación">
                      <select
                        {...register("estado_validacion")}
                        style={{ width: "100%", padding: 8, borderRadius: 6 }}
                      >
                        <option value="valido">valido</option>
                        <option value="advertencia">advertencia</option>
                        <option value="conflicto">conflicto</option>
                      </select>
                    </Field> */}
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
                  disabled={isSubmitting || isMutating}
                >
                  Cancelar
                </Button>
                <Button
                  variant="solid"
                  type="submit"
                  disabled={!isValid || creatingWithoutOrder || isMutating}
                  loading={isSubmitting || isMutating}
                >
                  {isEdit ? "Guardar cambios" : "Crear"}
                </Button>

              </DialogFooter>
            </form>
          </FormProvider>

          <DialogCloseTrigger />
        </DialogContent>
      </DialogRoot>
      {/* === Modal de progreso (se cierra solo cuando termina la mutación) === */}
      <DialogRoot
        open={isMutating}
        onOpenChange={() => { /* bloqueamos el cierre manual mientras procesa */ }}
        size="xs"
        placement="center"
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {isEdit ? "Guardando cambios…" : "Creando asignación…"}
            </DialogTitle>
          </DialogHeader>
          <DialogBody>
            <VStack align="center" gap={3} py={2}>
              <Spinner />
              <Text fontSize="sm" color="fg.muted" textAlign="center">
                {repetirCadaDias > 0
                  ? "Procesando y generando repeticiones…"
                  : "Procesando…"}
              </Text>
            </VStack>
          </DialogBody>
        </DialogContent>
      </DialogRoot>
    </>
  )
}
