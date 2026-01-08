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
import { useTranslation } from "react-i18next"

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
import { useDisponibilidad } from "@/hooks/useDisponibilidad"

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
  fecha: string // YYYY-MM-DD
  hora_inicio: string // HH:mm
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
  const { t } = useTranslation("$dominio")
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
    queryFn: () =>
      AsignacionesService.asignacionesObtenerAsignacion(asignacionId!),
    enabled: isEdit,
  })

  const effectiveOrderId = useMemo(
    () => orderId ?? (asignacion ? String(asignacion.orden_id) : undefined),
    [orderId, asignacion],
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
  const [pendingOpcionId, setPendingOpcionId] = useState<string>("")
  const [showForceOnConflict, setShowForceOnConflict] = useState(false)

  useEffect(() => {
    if (!asignacion) return
    const optId = asignacion?.opcion_servicio_id
      ? String(asignacion.opcion_servicio_id)
      : ""
    reset({
      zona_id: String(asignacion.zona_id),
      tipo_servicio_id: String(asignacion.tipo_servicio_id),
      opcion_servicio_id: optId,
      fecha: String(asignacion.fecha),
      hora_inicio: String(asignacion.hora_inicio).slice(0, 5),
      duracion_total: asignacion.duracion_total,
      estado_confirmacion: String(
        asignacion.estado_confirmacion,
      ).toLowerCase(),
      estado_validacion: String(
        asignacion.estado_validacion,
      ).toLowerCase(),
      forzar: false,
    })
    setPendingOpcionId(optId)
    setShowForceOnConflict(false)
  }, [asignacion, reset])

  useEffect(() => {
    if (!isOpen) {
      setShowForceOnConflict(false)
    }
  }, [isOpen])

  useEffect(() => {
    if (isEdit && !showForceOnConflict) {
      methods.setValue("forzar", false)
    }
  }, [isEdit, showForceOnConflict, methods])

  // ====== HORAS DISPONIBLES (endpoint /disponibilidad) ======
  const zonaId = watch("zona_id")
  const tipoServicioId = watch("tipo_servicio_id")
  const fechaSel = watch("fecha")
  const opcionServicioId = watch("opcion_servicio_id")
  const horaSeleccionada = watch("hora_inicio")

  // ---------- Festivos & jornadas no hábiles ----------
  const zonaActual = useMemo(
    () => (zonas ?? []).find((z: any) => String(z.id) === String(zonaId)),
    [zonas, zonaId],
  )

  const { data: festivosZona } = useQuery({
    queryKey: ["festivos-zona", zonaId],
    enabled: Boolean(zonaId),
    queryFn: async () => {
      const base = (OpenAPI as any)?.BASE || ""
      const cred = (OpenAPI as any)?.WITH_CREDENTIALS
        ? "include"
        : "same-origin"
      const url = `${String(base).replace(
        /\/$/,
        "",
      )}/festivos/?zona_id=${zonaId}`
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
    () =>
      (servicios ?? []).find(
        (s: any) => String(s.id) === String(tipoServicioIdValue),
      ),
    [servicios, tipoServicioIdValue],
  )

  // catálogo de opciones del servicio seleccionado
  const [opcionesServicio, setOpcionesServicio] = useState<any[]>([])
  const [loadingOpciones, setLoadingOpciones] = useState(false)
  const [opcionesServicioLoadedFor, setOpcionesServicioLoadedFor] = useState<string>("")
  const opcionesServicioLoaded =
    !tipoServicioId || opcionesServicioLoadedFor === String(tipoServicioId)

  useEffect(() => {
    let cancel = false
    setOpcionesServicio([])
    setOpcionesServicioLoadedFor("")
    if (!tipoServicioId) {
      methods.setValue("opcion_servicio_id", "")
      return
    }
    ;(async () => {
      setLoadingOpciones(true)
      try {
        const data =
          await OpcionesServicioService.opcionesServicioListarOpcionesPorServicio(
            tipoServicioId,
          )
        if (cancel) return
        const fetched = Array.isArray(data) ? data : []
        const currentOpt =
          methods.getValues("opcion_servicio_id") || pendingOpcionId || ""
        const exists = currentOpt
          ? fetched.some((o: any) => String(o.id) === String(currentOpt))
          : false

        let finalList = fetched
        if (currentOpt && !exists) {
          finalList = [
            {
              id: currentOpt,
              descripcion: t(
                "planningAssignmentModal.unlistedOptionLabel",
              ),
              servicio_id: tipoServicioId,
            },
            ...fetched,
          ]
        }
        setOpcionesServicio(finalList)
        if (pendingOpcionId && !methods.getValues("opcion_servicio_id")) {
          methods.setValue("opcion_servicio_id", pendingOpcionId)
        }
        if (!currentOpt && fetched.length === 0) {
          methods.setValue("opcion_servicio_id", "")
        }
      } catch {
        if (!cancel) {
          setOpcionesServicio([])
        }
      } finally {
        if (!cancel) {
          setLoadingOpciones(false)
          setOpcionesServicioLoadedFor(String(tipoServicioId))
        }
      }
    })()
    return () => {
      cancel = true
    }
  }, [tipoServicioId, methods, pendingOpcionId, t])

  const repetirCadaDias = useMemo(() => {
    const v = Number((servicioActual as any)?.repetir_cada ?? 0)
    return Number.isFinite(v) ? v : 0
  }, [servicioActual])

  const fechaFinCatalogo = useMemo(() => {
    const f = (servicioActual as any)?.fecha_fin
    return f ? String(f) : null
  }, [servicioActual])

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
    `${String(d.getDate()).padStart(2, "0")}/${String(
      d.getMonth() + 1,
    ).padStart(2, "0")}/${d.getFullYear()}`

  const servicioRepText = (s: any) => {
    if (!s) return ""
    const rep =
      Number(s?.repite_cada ?? s?.repetir_cada ?? s?.cada_dias ?? 0) || 0
    if (rep <= 0) return ""
    const fin = s?.fecha_fin ?? s?.fecha_fin_servicio ?? null
    if (fin) {
      const finDate = new Date(`${String(fin).slice(0, 10)}T00:00:00`)
      return t("planningAssignmentModal.serviceRepeat.withEnd", {
        days: rep,
        endDate: fmtES(finDate),
      })
    }
    return t("planningAssignmentModal.serviceRepeat.base", { days: rep })
  }

  const fechaBase = watch("fecha") || ""
  const textoAyudaRecurrencia = useMemo(() => {
    if (!repetirCadaDias || !fechaBase) return null
    const end1yExclusive = addYears(fechaBase, 1)
    const endCatExclusive = fechaFinCatalogo
      ? addDays(fechaFinCatalogo, 1)
      : null
    const exclusiveEnd = endCatExclusive
      ? endCatExclusive < end1yExclusive
        ? endCatExclusive
        : end1yExclusive
      : end1yExclusive
    const inclusiveHorizon = addDays(
      `${exclusiveEnd.getFullYear()}-${String(
        exclusiveEnd.getMonth() + 1,
      ).padStart(2, "0")}-${String(exclusiveEnd.getDate()).padStart(
        2,
        "0",
      )}`,
      -1,
    )

    const endDateStr = fmtES(inclusiveHorizon)

    if (fechaFinCatalogo) {
      const catEnd = fmtES(
        new Date(`${fechaFinCatalogo.slice(0, 10)}T00:00:00`),
      )
      return {
        msg: t(
          "planningAssignmentModal.recurringHelp.withCatalogEnd",
          {
            days: repetirCadaDias,
            endDate: endDateStr,
            catalogEndDate: catEnd,
          },
        ),
      }
    }

    return {
      msg: t("planningAssignmentModal.recurringHelp.oneYear", {
        days: repetirCadaDias,
        endDate: endDateStr,
      }),
    }
  }, [repetirCadaDias, fechaBase, fechaFinCatalogo, t])

  // --- HORAS DISPONIBLES usando hook useDisponibilidad + caché compartida ---
  const preferHora = (horaSeleccionada || "").slice(0, 5)

  // Paso 2: si el servicio tiene opciones, sólo consultamos disponibilidad cuando
  // haya una opción elegida y ya tengamos el catálogo cargado.
  const hasOpcionesForServicio = (opcionesServicio ?? []).length > 0

  const {
    slots: slotsDisponibilidad,
    isLoading: loadingHoras,
  } = useDisponibilidad({
    zonaId,
    fecha: fechaSel,
    tipoServicioId,
    opcionServicioId: opcionServicioId || undefined,
    cantidad: 1,
    preferHora,
    limit: 10,
    // sólo consultamos si hay zona + fecha + tipo_servicio,
    // la zona no está cerrada y, si el servicio tiene opciones, hay opción seleccionada
    enabled:
      isOpen &&
      !!zonaId &&
      !!fechaSel &&
      !!tipoServicioId &&
      !isZonaCerrada &&
      opcionesServicioLoaded &&
      (!hasOpcionesForServicio || !!opcionServicioId),
  })

  const horaOptions = useMemo(() => {
    // 1) Si falta info mínima, placeholder por defecto
    if (!zonaId || !fechaSel || (!tipoServicioId && !effectiveOrderId)) {
      return [
        {
          id: "",
          descripcion: t("planningAssignmentModal.selectHour"),
        },
      ]
    }

    // 2) Si la zona está cerrada, mostramos mensaje especial
    if (isZonaCerrada) {
      return [
        {
          id: "",
          descripcion: t("planningAssignmentModal.closedZoneOption"),
        },
      ]
    }

    // 3) Normalizamos slots → opciones del combo
    let optionsFromApi = slotsDisponibilidad.map((b) => {
      const hour = String(b.hora_inicio)
      const label =
        b.estado === "advertencia"
          ? t("planningAssignmentModal.hourWithWarningLabel", {
              hour,
            })
          : hour
      return { id: hour, descripcion: label }
    })

    // 4) Mantener la hora actual aunque ya no esté en la lista
    const current = horaSeleccionada
    if (
      current &&
      current !== "" &&
      !optionsFromApi.some((o) => o.id === current)
    ) {
      optionsFromApi = [
        {
          id: current,
          descripcion: t("planningAssignmentModal.hourCurrentLabel", {
            hour: current,
          }),
        },
        ...optionsFromApi,
      ]
    }

    return [
      {
        id: "",
        descripcion: t("planningAssignmentModal.selectHour"),
      },
      ...optionsFromApi,
    ]
  }, [
    zonaId,
    fechaSel,
    tipoServicioId,
    effectiveOrderId,
    isZonaCerrada,
    slotsDisponibilidad,
    horaSeleccionada,
    t,
  ])
  // ====== FIN HORAS DISPONIBLES ======

  // Opciones catálogos (con placeholder)
  const servicioOptions = useMemo(() => {
    const activos = (servicios ?? []).filter(
      (s: any) => (s as any)?.activo !== false,
    )
    const base = activos.map((s: any) => ({
      id: String(s.id),
      descripcion: s.nombre,
    }))

    const currentId = methods.getValues("tipo_servicio_id")
    const currentExists = base.some((o) => o.id === String(currentId))
    if (currentId && !currentExists) {
      const sOrig = (servicios ?? []).find(
        (s: any) => String(s.id) === String(currentId),
      )
      if (sOrig) {
        base.unshift({
          id: String(sOrig.id),
          descripcion: `${sOrig.nombre}${t(
            "planningAssignmentModal.inactiveServiceSuffix",
          )}`,
        })
      }
    }
    return [
      {
        id: "",
        descripcion: t("planningAssignmentModal.selectService"),
      },
      ...base,
    ]
  }, [servicios, methods, t])

  const zonaOptions = useMemo(
    () => [
      {
        id: "",
        descripcion: t("planningAssignmentModal.selectZone"),
      },
      ...(zonas ?? []).map((z: any) => ({
        id: String(z.id),
        descripcion: z.nombre,
      })),
    ],
    [zonas, t],
  )

  const invalidate = () =>
    qc.invalidateQueries({ queryKey: ["asignaciones"] })
  const onDone = () => {
    invalidate()
    onSuccess?.()
    onClose()
  }

  const createMutation = useMutation({
    mutationFn: (data: FormValues) =>
      AsignacionesService.asignacionesCrearAsignacion(
        {
          orden_id: effectiveOrderId as any,
          zona_id: data.zona_id as any,
          tipo_servicio_id: data.tipo_servicio_id as any,
          opcion_servicio_id: (data.opcion_servicio_id || null) as any,
          fecha: data.fecha as any,
          hora_inicio: (data.hora_inicio + ":00") as any,
          duracion_total: data.duracion_total,
          estado_validacion: data.estado_validacion as any,
          estado_confirmacion: data.estado_confirmacion as any,
        },
        !!data.forzar,
      ),
    onSuccess: () => {
      if (repetirCadaDias > 0) {
        showSuccessToast(
          t("planningAssignmentModal.toasts.createdWithRepetitions"),
        )
      } else {
        showSuccessToast(t("planningAssignmentModal.toasts.created"))
      }
      reset()
      onDone()
    },
    onError: () =>
      showErrorToast(t("planningAssignmentModal.toasts.createError")),
  })

  const updateMutation = useMutation({
    mutationFn: (data: FormValues) =>
      AsignacionesService.asignacionesActualizarAsignacion(
        asignacionId!,
        {
          zona_id: data.zona_id as any,
          tipo_servicio_id: data.tipo_servicio_id as any,
          opcion_servicio_id: (data.opcion_servicio_id || null) as any,
          fecha: data.fecha as any,
          hora_inicio: (data.hora_inicio + ":00") as any,
          duracion_total: data.duracion_total,
          estado_validacion: data.estado_validacion as any,
          estado_confirmacion: data.estado_confirmacion as any,
          orden_id: effectiveOrderId as any,
        },
        !!data.forzar,
      ),
    onSuccess: () => {
      showSuccessToast(t("planningAssignmentModal.toasts.updated"))
      onDone()
    },
    onError: (err: any) => {
      if (err?.status === 409) {
        setShowForceOnConflict(true)
        showErrorToast(
          t("planningAssignmentModal.toasts.updateConflict"),
        )
        return
      }
      showErrorToast(t("planningAssignmentModal.toasts.updateError"))
    },
  })

  const onSubmit = (values: FormValues) => {
    if (isEdit) return updateMutation.mutate(values)
    if (!orderId) {
      showErrorToast(t("planningAssignmentModal.orderRequired"))
      return
    }
    return createMutation.mutate(values)
  }

  const isMutating = createMutation.isPending || updateMutation.isPending

  register("hora_inicio", {
    validate: (v) =>
      (v && v !== "") ||
      t("planningAssignmentModal.validation.selectHour"),
  })

  const showForceCheckbox = !isEdit || showForceOnConflict

  const serviceFieldLabel = orderId
    ? t("planningAssignmentModal.fields.serviceTypeWithHint")
    : t("planningAssignmentModal.fields.serviceType")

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
                  <DialogTitle>
                    {isEdit
                      ? t("planningAssignmentModal.title.edit")
                      : t("planningAssignmentModal.title.new")}
                  </DialogTitle>
                  {effectiveOrderId && (
                    <Tag.Root
                      variant="subtle"
                      size="sm"
                      colorPalette="blue"
                    >
                      <Tag.Label>
                        {t("planningAssignmentModal.orderTag", {
                          id: String(effectiveOrderId).slice(-6),
                        })}
                      </Tag.Label>
                    </Tag.Root>
                  )}
                </Flex>
              </DialogHeader>

              <DialogBody>
                <Text mb={4}>
                  {isEdit
                    ? t("planningAssignmentModal.description.edit")
                    : t("planningAssignmentModal.description.new")}
                </Text>
                {!isEdit && !orderId && (
                  <Text mb={3} fontSize="sm" color="red.600">
                    {t("planningAssignmentModal.orderRequired")}
                  </Text>
                )}

                {Boolean(zonaId && fechaSel) && isZonaCerrada && (
                  <Box
                    p={3}
                    mb={4}
                    border="1px solid var(--chakra-colors-yellow-200)"
                    bg="yellow.50"
                    borderRadius="lg"
                  >
                    <Text fontWeight="semibold">
                      {t("planningAssignmentModal.zoneClosed.title", {
                        zoneName: (zonaActual as any)?.nombre ?? zonaId,
                        date: fechaSel,
                      })}
                    </Text>
                    <Text fontSize="sm" color="gray.700">
                      {t("planningAssignmentModal.zoneClosed.subtitle")}
                    </Text>
                  </Box>
                )}

                {loadingAsignacion && isEdit ? (
                  <Flex justify="center" py={4}>
                    <Spinner />
                  </Flex>
                ) : (
                  <VStack gap={4} align="stretch">
                    <Field
                      required
                      label={t("planningAssignmentModal.fields.zone")}
                      invalid={!!errors.zona_id}
                      errorText={errors.zona_id?.message as any}
                    >
                      {loadingZonas ? (
                        <Flex justify="center">
                          <Spinner />
                        </Flex>
                      ) : (
                        <ComboBox
                          name="zona_id"
                          label=""
                          options={zonaOptions}
                          isRequired
                        />
                      )}
                    </Field>

                    <Field
                      label={serviceFieldLabel}
                      invalid={!!errors.tipo_servicio_id}
                      errorText={errors.tipo_servicio_id?.message as any}
                    >
                      {loadingServicios ? (
                        <Flex justify="center">
                          <Spinner />
                        </Flex>
                      ) : (
                        <>
                          <ComboBox
                            name="tipo_servicio_id"
                            label=""
                            options={servicioOptions}
                            isRequired={!orderId}
                          />
                          {servicioActual &&
                            servicioRepText(servicioActual) && (
                              <Text
                                fontSize="xs"
                                color="fg.muted"
                                mt={1}
                              >
                                {servicioRepText(servicioActual)}
                              </Text>
                            )}
                        </>
                      )}
                    </Field>

                    {(opcionesServicio ?? []).length > 0 && (
                      <Field
                        label={t(
                          "planningAssignmentModal.fields.optionTramo",
                        )}
                      >
                        {loadingOpciones ? (
                          <Flex justify="center">
                            <Spinner />
                          </Flex>
                        ) : (
                          <select
                            {...register("opcion_servicio_id")}
                            style={{
                              width: "100%",
                              padding: 8,
                              borderRadius: 6,
                            }}
                          >
                            <option value="">
                              {t(
                                "planningAssignmentModal.fields.optionTramoPlaceholder",
                              )}
                            </option>
                            {opcionesServicio.map((o: any) => (
                              <option key={o.id} value={o.id}>
                                {o.descripcion ?? o.nombre ?? o.id}
                                {o?.activo === false
                                  ? t(
                                      "planningAssignmentModal.optionInactiveSuffix",
                                    )
                                  : ""}
                              </option>
                            ))}
                          </select>
                        )}
                        {(() => {
                          const o = (opcionesServicio ?? []).find(
                            (x: any) =>
                              String(x.id) ===
                              String(opcionServicioId),
                          )
                          const rep =
                            Number(o?.repetir_cada ?? 0) || 0
                          return rep > 0 ? (
                            <Text
                              fontSize="xs"
                              color="fg.muted"
                              mt={1}
                            >
                              {t(
                                "planningAssignmentModal.optionRepeat",
                                { days: rep },
                              )}
                            </Text>
                          ) : null
                        })()}
                      </Field>
                    )}

                    <Flex gap={3} wrap="wrap">
                      <Field
                        required
                        label={t("planningAssignmentModal.fields.date")}
                        invalid={!!errors.fecha}
                        errorText={errors.fecha?.message}
                      >
                        <Input
                          type="date"
                          {...register("fecha", {
                            required: t(
                              "planningAssignmentModal.validation.dateRequired",
                            ),
                          })}
                        />
                      </Field>

                      <Field
                        required
                        label={t("planningAssignmentModal.fields.time")}
                        invalid={!!errors.hora_inicio}
                        errorText={errors.hora_inicio?.message}
                      >
                        {loadingHoras ? (
                          <Flex justify="center">
                            <Spinner />
                          </Flex>
                        ) : (
                          <ComboBox
                            name="hora_inicio"
                            label=""
                            options={horaOptions}
                            isRequired
                          />
                        )}
                      </Field>

                      <Field
                        required
                        label={t(
                          "planningAssignmentModal.fields.duration",
                        )}
                        invalid={!!errors.duracion_total}
                        errorText={errors.duracion_total?.message}
                      >
                        <Input
                          type="number"
                          min={15}
                          step={15}
                          {...register("duracion_total", {
                            required: t(
                              "planningAssignmentModal.validation.durationRequired",
                            ),
                            valueAsNumber: true,
                            min: {
                              value: 15,
                              message: t(
                                "planningAssignmentModal.validation.durationMin",
                              ),
                            },
                          })}
                        />
                      </Field>
                    </Flex>

                    {textoAyudaRecurrencia && (
                      <Box mt={-1}>
                        <Text fontSize="xs" color="fg.muted">
                          {textoAyudaRecurrencia.msg}
                        </Text>
                      </Box>
                    )}

                    <Flex gap={3} wrap="wrap">
                      <Field
                        label={t(
                          "planningAssignmentModal.fields.confirmationStatus",
                        )}
                      >
                        <select
                          {...register("estado_confirmacion")}
                          style={{
                            width: "100%",
                            padding: 8,
                            borderRadius: 6,
                          }}
                        >
                          <option value="pendiente">
                            {t(
                              "planningAssignmentModal.confirmationStatus.pending",
                            )}
                          </option>
                          <option value="confirmado">
                            {t(
                              "planningAssignmentModal.confirmationStatus.confirmed",
                            )}
                          </option>
                          <option value="realizado">
                            {t(
                              "planningAssignmentModal.confirmationStatus.completed",
                            )}
                          </option>
                        </select>
                      </Field>
                    </Flex>

                    {showForceCheckbox && (
                      <Controller
                        control={control}
                        name="forzar"
                        render={({ field }) => (
                          <Field>
                            <Checkbox
                              checked={!!field.value}
                              onCheckedChange={({ checked }) =>
                                field.onChange(checked)
                              }
                            >
                              {t(
                                "planningAssignmentModal.forceAssignmentLabel",
                              )}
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
                  {t("planningAssignmentModal.buttons.cancel")}
                </Button>
                <Button
                  variant="solid"
                  type="submit"
                  disabled={
                    !isValid || creatingWithoutOrder || isMutating
                  }
                  loading={isSubmitting || isMutating}
                >
                  {isEdit
                    ? t(
                        "planningAssignmentModal.buttons.saveChanges",
                      )
                    : t("planningAssignmentModal.buttons.create")}
                </Button>
              </DialogFooter>
            </form>
          </FormProvider>

          <DialogCloseTrigger />
        </DialogContent>
      </DialogRoot>

      {/* Modal de “procesando…” mientras se crean/actualizan asignaciones */}
      <DialogRoot
        open={isMutating}
        onOpenChange={() => {
          /* bloqueamos el cierre manual mientras procesa */
        }}
        size="xs"
        placement="center"
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {isEdit
                ? t(
                    "planningAssignmentModal.savingDialog.titleEdit",
                  )
                : t(
                    "planningAssignmentModal.savingDialog.titleNew",
                  )}
            </DialogTitle>
          </DialogHeader>
          <DialogBody>
            <VStack align="center" gap={3} py={2}>
              <Spinner />
              <Text
                fontSize="sm"
                color="fg.muted"
                textAlign="center"
              >
                {repetirCadaDias > 0
                  ? t(
                      "planningAssignmentModal.savingDialog.processingWithRecurrent",
                    )
                  : t(
                      "planningAssignmentModal.savingDialog.processing",
                    )}
              </Text>
            </VStack>
          </DialogBody>
        </DialogContent>
      </DialogRoot>
    </>
  )
}
