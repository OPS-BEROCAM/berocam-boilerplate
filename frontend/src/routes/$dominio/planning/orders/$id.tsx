// =============================
// src/routes/$dominio/planning/orders/$id.tsx
// Detalle de una Orden: cabecera + servicios (CRUD) + asignación
// AUTO: al confirmar la orden, confirmar la PRIMERA asignación vinculada
// =============================

import { createRoute, useNavigate } from "@tanstack/react-router"
import { DominioLayoutRoute } from "../../_layout"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Box, Button, Container, Heading, HStack, Spinner, Text,
  Table, Tag, Input, VStack, Flex, chakra, Dialog, Tabs
} from "@chakra-ui/react"
import {
  OrdenServicioService,
  DetalleOrdenServicioService,
  ServiciosService,
  AsignacionesService,
  ZonasGeograficasService,
  ServicioAsignadoUpdate,
  EstadoConfirmacion,
  OpcionesServicioService,
  RecursosService,
} from "@/client"
import { useState, useMemo, useEffect } from "react"
import { useDominio } from "@/hooks/useDominio"
import useCustomToast from "@/hooks/useCustomToast"

const CSelect = chakra("select")
type UUID = string

export const DominioPlanningOrderDetailRoute = createRoute({
  path: "/planning/orders/$id",
  getParentRoute: () => DominioLayoutRoute,
  component: OrderDetailPage,
})

const money = (n?: number) =>
  typeof n === "number" && isFinite(n)
    ? n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : "0.00"

const calcTotal = (cantidad: number, unit: number) =>
  Number.isFinite(cantidad) && Number.isFinite(unit) ? +(cantidad * unit).toFixed(2) : 0

const opcionRepText = (o?: any) => {
  if (!o) return ""
  const rep = Number(o?.repetir_cada ?? 0) || 0
  return rep > 0 ? `Repite (opción): cada ${rep} día(s)` : ""
}
// Id de opción robusto: acepta múltiples nombres posibles
const opcionIdFromDetalle = (d: any): string => {
  const oid =
    d?.opcion_servicio_id ??
    d?.opcion_id ??
    d?.opcionServicioId ??
    d?.opcion?.id ??
    d?.opcion_servicio?.id ??
    null
  return oid ? String(oid) : ""
}

// Recurrencia robusta 
const opcionRepTextRobusto = (o?: any) => {
  if (!o) return ""
  const rep =
    Number(o?.repetir_cada ?? o?.repite_cada ?? 0) || 0
  return rep > 0 ? `Repite (opción): cada ${rep} día(s)` : ""
}


// === helpers de color y formateo (como en dashboard) ===
const confirmacionColors: Record<string, string> = {
  pendiente: "#fef3c7",   // ámbar claro
  confirmado: "#d1fae5",  // verde claro
  realizado: "#e0e7ff",   // índigo claro
}

const orderEstadoColors: Record<string, string> = {
  pendiente: "#fef3c7",
  confirmada: "#d1fae5",
  reagendada: "#e0e7ff",
  cancelada: "#fee2e2",
  finalizada: "#c7d2fe",
}

const capitalize = (s?: string) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "")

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

/** Partes para "Cuenta de facturación" (tipo en negrita)
 * Formato: tipo_cliente/nombre + (Persona -> apellido_1 apellido_2) | (Empresa -> numero_documento)
 */
const cuentaFacturacionParts = (c?: any) => {
  if (!c) return { tipo: "", nombre: "—", extra: "" }
  const tipo = String(c?.tipo_cliente ?? "").trim()
  const nombre = (String(c?.nombre ?? "").trim() || "-")
  const ap1 = String(c?.apellido_1 ?? "").trim()
  const ap2 = String(c?.apellido_2 ?? "").trim()
  const doc = String(c?.numero_documento ?? "").trim()
  let extra = ""
  let tipoCuenta = ""
  if (tipo.toLowerCase() === "persona") {
    tipoCuenta = "Persona"
    extra = [ap1, ap2].filter(Boolean).join(" ")
  } else if (tipo.toLowerCase() === "empresa") {
    tipoCuenta = "Empresa"
    extra = doc
  }
  return { tipoCuenta, nombre, extra }
}

function formatDireccion(d?: any): string {
  if (!d) return "—"
  const calleNum = [d?.calle, d?.numero_calle != null && d?.numero_calle !== "" ? String(d.numero_calle) : ""]
    .filter(Boolean)
    .join(" ")
  const parts = [
    calleNum,
    d?.referencia,
    d?.sector,
    d?.poblacion,
    d?.provincia,
    d?.codigo_postal,
  ]
    .map((x) => (x ?? "").toString().trim())
    .filter(Boolean)
  return parts.length ? parts.join(", ") : (String(d?.etiqueta ?? "").trim() || "—")
}


function OrderDetailPage() {
  const { id } = DominioPlanningOrderDetailRoute.useParams()
  const navigate = useNavigate()
  const dominioVal = useDominio()
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  // === Catálogo de zonas -> helper para mostrar nombre en vez de UUID
  const { data: zonas = [] } = useQuery({
    queryKey: ["zonas"],
    queryFn: () => ZonasGeograficasService.zonasGeograficasListarZonas(),
    staleTime: 5 * 60_000,
  })

  const zonaNombre = useMemo(() => {
    const m = new Map<string, string>()
    ;(zonas ?? []).forEach((z: any) => m.set(String(z.id), z.nombre))
    return (id?: any) => {
      const key = String(id ?? "")
      if (!key) return "—"
      return m.get(key) ?? key.slice(0, 6)
    }
  }, [zonas])

  // Catálogo de servicios
  const { data: servicios } = useQuery({
    queryKey: ["servicios"],
    queryFn: () => ServiciosService.serviciosListarServicios(),
    staleTime: 5 * 60_000,
  })

  // Catálogo de recursos (para responsables)
  const { data: recursos = [] } = useQuery({
    queryKey: ["recursos"],
    queryFn: () => RecursosService.recursosListarRecursos(),
    staleTime: 5 * 60_000,
  })

  const isActive = (v: any) =>
    v === true || v === 1 || v === "1" || v === "true";

  // Solo servicios activos para el selector del modal "Añadir servicio"
  const serviciosActivos = useMemo(
    () => (servicios ?? []).filter((s: any) => isActive((s as any)?.activo)),
    [servicios]
  )

  // Orden
  const { data: orden, isLoading, error } = useQuery({
    queryKey: ["orden", id],
    queryFn: () => OrdenServicioService.ordenServicioObtenerOrdenServicio(id),
  })

  // Asignaciones de la orden (leer SIEMPRE por orden_id)
  const { data: asignaciones = [], isFetching: fetchingAsignaciones } = useQuery({
    queryKey: ["asignaciones-orden", id],
    queryFn: async () => {
      const Svc: any = AsignacionesService as any
      const direct =
        Svc.asignacionesListarPorOrden ??
        Svc.asignacionesListarAsignacionesPorOrden ??
        Svc.listarPorOrden ??
        null
      if (direct) return (await direct(id)) ?? []
      const list: any[] =
        (await (Svc.asignacionesListarAsignaciones?.() ?? Svc.list?.())) ?? []
      return list.filter((a) => String(a.orden_id) === String(id))
    },
    staleTime: 30_000,
  })

  // --- Helper: fecha+hora -> timestamp
  function toTS(a: any): number {
    const f = String(a?.fecha ?? "")
    const h = String(a?.hora_inicio ?? "")
    const hhmm = h.length >= 5 ? h.slice(0, 5) : h
    const iso = `${f}T${hhmm || "00:00"}:00`
    const t = Date.parse(iso)
    return isNaN(t) ? 0 : t
  }

  // Ordenadas por cercanía a "ahora": primero futuras (más próximas -> más lejanas),
  // luego pasadas (más recientes -> más antiguas)
  const sortedAsignaciones = useMemo(() => {
    const now = Date.now()
    return [...(asignaciones ?? [])].sort((a, b) => {
      const ta = toTS(a)
      const tb = toTS(b)
      const aFuture = ta >= now
      const bFuture = tb >= now

      // Futuras primero
      if (aFuture !== bFuture) return aFuture ? -1 : 1

      // Dentro del mismo grupo: por proximidad a ahora
      const da = Math.abs(ta - now)
      const db = Math.abs(tb - now)
      if (da !== db) return da - db

      // Desempate estable por timestamp
      return ta - tb
    })
  }, [asignaciones])

  // Asignación visible…
  const asignacionActual = useMemo(() => {
    if (!sortedAsignaciones.length) return null

    const d = new Date()
    const todayStr =
      `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
    const now = Date.now()

    const delDia = sortedAsignaciones.filter(a => String(a.fecha) === todayStr)
    if (delDia.length) {
      return delDia.reduce((best, a) => {
        const delta = Math.abs(toTS(a) - now)
        const bestDelta = Math.abs(toTS(best) - now)
        return delta < bestDelta ? a : best
      }, delDia[0])
    }

    const futuras = sortedAsignaciones.filter(a => toTS(a) >= now)
    return futuras[0] ?? sortedAsignaciones[0] ?? null
  }, [sortedAsignaciones])

  // Poner la asignación visible al principio
  const asignacionesParaTabla = useMemo(() => {
    if (!sortedAsignaciones.length) return []
    if (!asignacionActual) return sortedAsignaciones
    const idActual = String(asignacionActual.id)
    const resto = sortedAsignaciones.filter(a => String(a.id) !== idActual)
    return [asignacionActual, ...resto]
  }, [sortedAsignaciones, asignacionActual])


  const servicioInfo = useMemo(() => {
    const m = new Map<string, { nombre: string; descripcion?: string }>()
    ;(servicios ?? []).forEach((s: any) =>
      m.set(String(s.id), { nombre: s.nombre, descripcion: (s as any)?.descripcion ?? "" })
    )
    return (sid?: string) =>
      sid ? m.get(String(sid)) ?? { nombre: String(sid).slice(0, 6), descripcion: "" } : undefined
  }, [servicios])

  const prefillAvailability = useMemo(() => {
    const detalles = ((orden as any)?.detalles ?? []) as Array<{ servicio_id: string }>
    const servicioId =
      (asignacionActual && asignacionActual.tipo_servicio_id && String(asignacionActual.tipo_servicio_id)) ||
      (detalles[0] && String(detalles[0].servicio_id)) ||
      ""
    const zonaId = (asignacionActual && asignacionActual.zona_id && String(asignacionActual.zona_id)) || ""
    const fecha = (asignacionActual && asignacionActual.fecha) || new Date().toISOString().slice(0, 10)
    return { zonaId, servicioId, fecha }
  }, [asignacionActual, orden])

  // --- Recursos tipo "persona" y responsable actual ---
  const recursosPersona = useMemo(
    () => (recursos ?? []).filter((r: any) => (r as any).es_persona),
    [recursos]
  )

  const responsableRecursoId =
    (orden as any)?.responsable_recurso_id
      ? String((orden as any).responsable_recurso_id)
      : ""

  const recursoResponsable = useMemo(() => {
    if (!responsableRecursoId) return null
    return (recursosPersona as any[]).find(
      (r: any) => String(r.id) === responsableRecursoId
    ) ?? null
  }, [responsableRecursoId, recursosPersona])

  // ------- Alta rápida de línea -------
  const [nuevoServicioId, setNuevoServicioId] = useState<string>("")
  const [opciones, setOpciones] = useState<any[]>([])
  const [opcionId, setOpcionId] = useState<string>("")
  const [cantidad, setCantidad] = useState<number>(1)
  const [descripcion, setDescripcion] = useState<string>("")
  const [precioUnitario, setPrecioUnitario] = useState<number>(0)
  const totalLinea = calcTotal(cantidad, precioUnitario)

  // Cargar opciones al cambiar el servicio (modal Añadir)
  useEffect(() => {
    let cancel = false
    setOpcionId("")
    setOpciones([])
    if (!nuevoServicioId) return

    ;(async () => {
      try {
        const data =
          await (OpcionesServicioService as any)
            .opcionesServicioListarOpcionesPorServicio(nuevoServicioId)
        if (!cancel) setOpciones(Array.isArray(data) ? data : [])
      } catch {
        if (!cancel) setOpciones([])
      }
    })()

    return () => { cancel = true }
  }, [nuevoServicioId])

  // Modal Añadir servicio
  const [isAddOpen, setIsAddOpen] = useState(false)
  const openAdd = () => {
    setNuevoServicioId("")
    setOpcionId("")
    setOpciones([])
    setCantidad(1)
    setDescripcion("")
    setPrecioUnitario(0)
    setIsAddOpen(true)
  }
  const closeAdd = () => setIsAddOpen(false)

  const addLinea = useMutation({
    mutationFn: async () =>
      DetalleOrdenServicioService.detalleOrdenServicioCrearDetalleOrdenServicio({
        orden_id: id as any,
        servicio_id: nuevoServicioId as any,
        opcion_servicio_id: opcionId || null,
        cantidad,
        descripcion,
        precio_unitario: precioUnitario,
        total: totalLinea,
      }),
    onSuccess: () => {
      showSuccessToast("Servicio añadido")
      qc.invalidateQueries({ queryKey: ["orden", id] })
      closeAdd()
    },
    onError: () => showErrorToast("No se pudo añadir"),
  })

  const removeLinea = useMutation({
    mutationFn: (detalleId: UUID) =>
      DetalleOrdenServicioService.detalleOrdenServicioEliminarDetalleOrdenServicio(detalleId),
    onSuccess: () => {
      showSuccessToast("Servicio eliminado")
      qc.invalidateQueries({ queryKey: ["orden", id] })
    },
    onError: () => showErrorToast("No se pudo eliminar"),
  })

  // === modal para conflicto de validación ===
  const [forceDialogOpen, setForceDialogOpen] = useState(false)
  const [forceAsignacion, setForceAsignacion] = useState<any | null>(null)
  const [forceMode, setForceMode] = useState<"confirmar" | "finalizar">("confirmar")

  const conflictDescription = (a: any) => {
    const arr =
      (a?.motivos_conflicto as string[]) ||
      (a?.motivos as string[]) ||
      (a?.detalle_validacion as string[]) ||
      (a?.conflictos as string[]) ||
      null
    if (Array.isArray(arr) && arr.length) return arr.join(" · ")
    const str =
      (a?.motivo_conflicto as string) ||
      (a?.detalle_conflicto as string) ||
      (a?.validacion_mensaje as string) ||
      ""
    return str || "La validación devolvió 'conflicto' (capacidad, solapamientos o restricciones horarias)."
  }

  const confirmarPrimeraAsignacion = useMutation({
    mutationKey: ["confirmar-primera-asignacion", id],
    mutationFn: async (input: { a: any; force?: boolean }) => {
      const a = input.a
      const payload: any = {
        zona_id: a.zona_id,
        tipo_servicio_id: a.tipo_servicio_id,
        fecha: a.fecha,
        hora_inicio: a.hora_inicio,
        duracion_total: a.duracion_total ?? 60,
        orden_id: a.orden_id,
        estado_validacion: a.estado_validacion ?? "pendiente",
        estado_confirmacion: EstadoConfirmacion.CONFIRMADO,
        ...(a.recurso_id ? { recurso_id: a.recurso_id } : {}),
        ...(a.tecnico_id ? { tecnico_id: a.tecnico_id } : {}),
      } as any

      return AsignacionesService.asignacionesActualizarAsignacion(
        String(a.id),
        payload,
        input.force === true // <- clave: forzar va en QUERY
      )
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
      qc.invalidateQueries({ queryKey: ["orden", id] })
      showSuccessToast("Asignación confirmada")
    },
    onError: () => showErrorToast("No se pudo confirmar la asignación"),
  })

  // --- Modal: enviar QR al operador ---
  const [sendQrOpen, setSendQrOpen] = useState(false)
  const [operadorTelefono, setOperadorTelefono] = useState("")

  // --- Modal: asignar responsable (recurso persona) ---
  const [assignRespOpen, setAssignRespOpen] = useState(false)
  const [selectedResponsableId, setSelectedResponsableId] = useState<string>("")

  useEffect(() => {
    if (!assignRespOpen) return
    const actualId = responsableRecursoId
    const firstPersona =
      (recursosPersona[0] as any)?.id
        ? String((recursosPersona[0] as any).id)
        : ""
    setSelectedResponsableId(actualId || firstPersona || "")
  }, [assignRespOpen, responsableRecursoId, recursosPersona])

  const asignarResponsable = useMutation({
    mutationKey: ["asignar-responsable", id],
    mutationFn: async (recursoId: string) =>
      (OrdenServicioService as any).ordenServicioAsignarResponsableOrden(id, {
        recurso_id: recursoId,
      }),
    onSuccess: (data: any) => {
      if (data?.ok === false) {
        showErrorToast(
          data.detail ||
          "Se asignó el responsable, pero falló el envío por WhatsApp."
        )
      } else {
        showSuccessToast("Responsable asignado y notificado.")
        setAssignRespOpen(false)
      }
      qc.invalidateQueries({ queryKey: ["orden", id] })
    },
    onError: (err: any) => {
      showErrorToast(
        (err?.body as any)?.detail ||
        "Error inesperado al asignar el responsable"
      )
    },
  })

  // === Finalizar (resolver) con soporte de ?forzar= ===
  const resolverAsignacionActual = useMutation({
    mutationKey: ["resolver-asignacion-actual", id],
    mutationFn: async (input: { a: any; force?: boolean }) => {
      const a = input.a
      const payload: ServicioAsignadoUpdate = {
        zona_id: a.zona_id,
        tipo_servicio_id: a.tipo_servicio_id,
        fecha: a.fecha,
        hora_inicio: a.hora_inicio,
        duracion_total: a.duracion_total ?? 60,
        orden_id: a.orden_id,
        estado_validacion: a.estado_validacion ?? "pendiente",
        estado_confirmacion: "realizado",
        ...(a.recurso_id ? { recurso_id: a.recurso_id } : {}),
        ...(a.tecnico_id ? { tecnico_id: a.tecnico_id } : {}),
      } as any

      return AsignacionesService.asignacionesActualizarAsignacion(
        String(a.id),
        payload,
        input.force === true // <- clave: forzar va en QUERY
      )
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
      qc.invalidateQueries({ queryKey: ["orden", id] })
      showSuccessToast("Asignación resuelta")
    },
    onError: () => showErrorToast("No se pudo resolver la asignación"),
  })

  const enviarQrOperador = useMutation({
    mutationKey: ["enviar-qr-operador", id],
    mutationFn: async (telefono: string) =>
      (OrdenServicioService as any).ordenServicioEnviarQrOperador(id, { telefono }),
    onSuccess: (data) => {
      if (data.ok) {
        showSuccessToast("QR enviado al operador")
        setSendQrOpen(false)
        setOperadorTelefono("")
      }
      else {
        showErrorToast(data.detail || "Se generó el enlace pero falló el envío por WhatsApp")
      }
    },
    onError: (err: any) => {
      showErrorToast(
        (err?.body as any)?.detail || "Error inesperado al enviar el QR al operador"
      )
    },
  })

  const cambiarEstado = useMutation({
    mutationFn: (arg: string | { nuevo_estado: string; forzar?: boolean }) => {
      const payload = typeof arg === "string" ? { nuevo_estado: arg } : arg
      return OrdenServicioService.ordenServicioCambiarEstadoOrden(id, payload as any)
    },
    onSuccess: () => {
      showSuccessToast("Estado actualizado")
      qc.invalidateQueries({ queryKey: ["orden", id] })
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
    },
    onError: () => showErrorToast("No se pudo cambiar el estado"),
  })

  const eliminarAsignacion = useMutation({
    mutationFn: (asignacionId: UUID) =>
      AsignacionesService.asignacionesEliminarAsignacion(asignacionId),
    onSuccess: () => {
      showSuccessToast("Asignación eliminada")
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
      qc.invalidateQueries({ queryKey: ["orden", id] })
    },
    onError: () => showErrorToast("No se pudo eliminar la asignación"),
  })

  // ------ Editar línea (detalle) ------
  const [editLinea, setEditLinea] = useState<any | null>(null)

  // Estados para edición de opción
  const [editOpciones, setEditOpciones] = useState<any[]>([])
  const [editOpcionId, setEditOpcionId] = useState<string>("")

  const openEdit = (d: any) => {
    setEditLinea({ ...d })
    setEditOpciones([])
    const initialOpt =
      d?.opcion_servicio_id ??
      (d?.opcion_servicio ? d.opcion_servicio.id : null)
    setEditOpcionId(initialOpt ? String(initialOpt) : "")
  }
  const closeEdit = () => setEditLinea(null)

  // Cargar opciones del servicio de la línea a editar
  useEffect(() => {
    let cancel = false
    setEditOpciones([])
    const sid = editLinea?.servicio_id ? String(editLinea.servicio_id) : ""
    if (!sid) return
    ;(async () => {
      try {
        const data =
          await (OpcionesServicioService as any)
            .opcionesServicioListarOpcionesPorServicio(sid)
        if (!cancel) setEditOpciones(Array.isArray(data) ? data : [])
      } catch {
        if (!cancel) setEditOpciones([])
      }
    })()
    return () => { cancel = true }
  }, [editLinea?.servicio_id])

  const updateLinea = useMutation({
    mutationFn: async (payload: any) =>
      DetalleOrdenServicioService
        .detalleOrdenServicioActualizarDetalleOrdenServicio(String(editLinea.id), payload),
    onSuccess: () => {
      showSuccessToast("Línea actualizada")
      qc.invalidateQueries({ queryKey: ["orden", id] })
      closeEdit()
    },
    onError: () => showErrorToast("No se pudo actualizar la línea"),
  })

  // === (NUEVO) Cache local de opciones por id para mostrar nombre/recurrencia en la tabla
  const [opcionesById, setOpcionesById] = useState<Map<string, any>>(new Map())

  useEffect(() => {
    let cancel = false
    ;(async () => {
      try {
        const detalles: any[] = (orden?.detalles ?? []) as any[]
        if (!detalles.length) {
          if (!cancel) setOpcionesById(new Map())
          return
        }
        const servicioIds = Array.from(
          new Set(
            detalles
              .map(d => d?.servicio_id)
              .filter(Boolean)
              .map(String)
          )
        )
        const listByService = await Promise.all(
          servicioIds.map(sid =>
            (OpcionesServicioService as any)
              .opcionesServicioListarOpcionesPorServicio(sid)
              .catch(() => [])
          )
        )
        const map = new Map<string, any>()
        listByService.forEach(arr => {
          (arr ?? []).forEach((opt: any) => {
            if (opt?.id) map.set(String(opt.id), opt)
          })
        })
        if (!cancel) setOpcionesById(map)
      } catch {
        if (!cancel) setOpcionesById(new Map())
      }
    })()
    return () => { cancel = true }
  }, [orden?.detalles])

  const opcionDeDetalle = (d: any) => {
    if (d?.opcion_servicio) return d.opcion_servicio
    const oid = opcionIdFromDetalle(d)
    return oid ? opcionesById.get(oid) ?? null : null
  }


  // ---- Renders condicionales ----
  if (isLoading) {
    return (
      <Box display="flex" justifyContent="center" py={10}>
        <Spinner size="lg" />
      </Box>
    )
  }
  if (error || !orden) {
    return (
      <Container maxW="full" py={10}>
        <Heading size="md">Orden no encontrada</Heading>
      </Container>
    )
  }

  const cf = cuentaFacturacionParts((orden as any)?.cliente)

  return (
    <Container maxW="full" py={6}>
      {/* Cabecera */}
      <Box mb={4}>
        <Flex
          direction={{ base: "column", md: "row" }}
          justify="space-between"
          align={{ base: "stretch", md: "flex-start" }}
          gap={1}
        >
          <Box flex="1 1 auto">
            <Heading size="lg" mb={1}>Orden {orden.codigo}</Heading>
            <Text color="fg.muted">
              {/* Cuenta de facturación*/}
              <Text as="span" textDecoration="underline">Cuenta de facturación:</Text>{" "}
              {cf.tipoCuenta ? (
                <>
                  <Text as="span" fontWeight="bold">{cf.tipoCuenta}</Text>
                  {` - ${cf.nombre}${cf.extra ? ` ${cf.extra}` : ""}`}
                </>
              ) : (
                `${cf.nombre}${cf.extra ? ` ${cf.extra}` : ""}`
              )}
              <br />
              <Text as="span" textDecoration="underline">
                Dirección
              </Text>
              {`: ${formatDireccion((orden as any)?.direccion)}`}
              <br />
              <Text as="span" textDecoration="underline">
                Responsable
              </Text>
              {`: ${
                recursoResponsable
                  ? `${recursoResponsable.nombre}${
                    recursoResponsable.telefono ? " · " + recursoResponsable.telefono : ""
                  }`
                  : "—"
              }`}
            </Text>
          </Box>

          {/* Estado + acciones */}
          <Box borderWidth="1px" borderRadius="lg" bg="white" p={3} flexShrink={0} alignSelf={{ base: "stretch", md: "flex-start" }}>
            <HStack gap={6} align="center">
              {/* === Estado de la orden con color === */}
              <Box
                px={2}
                py={1}
                bg={orderEstadoColors[orden.estado ?? ""] ?? "gray.100"}
                border="1px solid"
                borderColor="gray.300"
                borderRadius="md"
                boxShadow="xs"
                fontSize="xs"
                fontWeight="semibold"
                minW="140px"
                textAlign="center"
              >
                Estado: {capitalize(orden.estado ?? "")}
              </Box>

              <HStack gap={2}>
                <Button
                  size="sm"
                  onClick={() => {
                    const visible = asignacionActual
                    if (visible?.estado_validacion === "conflicto") {
                      setForceAsignacion(visible)
                      setForceMode("confirmar")
                      setForceDialogOpen(true)
                      return
                    }
                    cambiarEstado.mutate("confirmada", {
                      onSuccess: () => {
                        if (visible?.id) {
                          confirmarPrimeraAsignacion.mutate({ a: visible })
                        }
                      },
                    })
                  }}
                  disabled={cambiarEstado.isPending || confirmarPrimeraAsignacion.isPending}
                >
                  Confirmar
                </Button>
                <Button
                  size="sm"
                  onClick={() => {
                    const visible = asignacionActual
                    if (visible?.estado_validacion === "conflicto") {
                      setForceAsignacion(visible)
                      setForceMode("finalizar")
                      setForceDialogOpen(true)
                      return
                    }
                    cambiarEstado.mutate("finalizada", {
                      onSuccess: () => {
                        if (visible?.id) {
                          resolverAsignacionActual.mutate({ a: visible, force: false })
                        }
                      },
                    })
                  }}
                  disabled={cambiarEstado.isPending || resolverAsignacionActual.isPending}
                >
                  Finalizar
                </Button>
                {/* NUEVO: asignar responsable (recurso persona) */}
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setAssignRespOpen(true)}
                  disabled={recursosPersona.length === 0 || asignarResponsable.isPending}
                >
                  Asignar responsable
                </Button>
                {/* NUEVO: enviar QR al operador */}
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setSendQrOpen(true)}
                  disabled={!asignacionActual || enviarQrOperador.isPending}
                >
                  Enviar QR operador
                </Button>
                <Button
                  size="sm"
                  colorPalette="red"
                  variant="subtle"
                  onClick={() =>
                    cambiarEstado.mutate(
                      { nuevo_estado: "cancelada" },
                      {
                        onSuccess: async () => {
                          try {
                            await Promise.allSettled(
                              (asignaciones ?? []).map((a: any) =>
                                AsignacionesService.asignacionesEliminarAsignacion(String(a.id))
                              )
                            )
                          } finally {
                            qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
                            qc.invalidateQueries({ queryKey: ["orden", id] })
                          }
                        },
                      }
                    )
                  }
                  disabled={cambiarEstado.isPending}
                >
                  Cancelar
                </Button>
              </HStack>
            </HStack>
          </Box>
        </Flex>
      </Box>

      <Tabs.Root defaultValue="asignacion" variant="subtle">
        <Tabs.List>
          <Tabs.Trigger value="asignacion">Asignación</Tabs.Trigger>
          <Tabs.Trigger value="servicios">Servicios de la orden</Tabs.Trigger>
        </Tabs.List>
        {/* --- TAB: ASIGNACIÓN --- */}
        <Tabs.Content value="asignacion">
          <Panel title="Asignación">
            {fetchingAsignaciones ? (
              <Spinner />
            ) : (asignaciones ?? []).length === 0 ? (
              <VStack align="start" gap={3}>
                <Text>No hay asignación.</Text>
                <Button
                  onClick={() =>
                    navigate({
                      to: "/$dominio/planning/new",
                      params: { dominio: dominioVal! },
                      search: { orderId: String(orden.id) },
                    })
                  }
                >
                  Solicitar asignación
                </Button>
              </VStack>
            ) : (
              <VStack align="start" gap={3}>
                {asignacionActual && (
                  <Flex
                    direction={{ base: "column", md: "row" }}
                    align={{ base: "flex-start", md: "center" }}
                    justify="space-between"
                    gap={3}
                    w="full"
                  >
                    <HStack gap={2} wrap="wrap">
                      <Tag.Root><Tag.Label>Fecha: {asignacionActual.fecha}</Tag.Label></Tag.Root>
                      <Tag.Root><Tag.Label>Hora: {String(asignacionActual.hora_inicio ?? "").slice(0, 5)}</Tag.Label></Tag.Root>
                      {"duracion_total" in asignacionActual && (
                        <Tag.Root><Tag.Label>Duración: {asignacionActual.duracion_total} min</Tag.Label></Tag.Root>
                      )}
                      {"estado_confirmacion" in asignacionActual && (
                        <Box
                          px={2}
                          py={1}
                          bg={confirmacionColors[asignacionActual.estado_confirmacion ?? ""] ?? "gray.100"}
                          border="1px solid"
                          borderColor="gray.300"
                          borderRadius="md"
                          boxShadow="xs"
                          fontSize="xs"
                          fontWeight="semibold"
                          display="inline-block"
                          minW="84px"
                          textAlign="center"
                        >
                          Estado: {capitalize(asignacionActual.estado_confirmacion ?? "")}
                        </Box>
                      )}
                      {"estado_validacion" in asignacionActual && (
                        <Tag.Root><Tag.Label>Validación: {asignacionActual.estado_validacion}</Tag.Label></Tag.Root>
                      )}
                    </HStack>

                    <HStack gap={2} wrap="wrap" justify="flex-end">
                      <Button
                        variant="subtle"
                        onClick={() =>
                          navigate({
                            to: "/$dominio/planning/new",
                            params: { dominio: dominioVal! },
                            search: { asignacionId: String(asignacionActual.id) },
                          })
                        }
                      >
                        Editar
                      </Button>
                      <Button
                        variant="subtle"
                        colorPalette="red"
                        onClick={() => eliminarAsignacion.mutate(String(asignacionActual.id))}
                      >
                        Eliminar
                      </Button>
                      <Button
                        onClick={() =>
                          navigate({
                            to: "/$dominio/planning/availability",
                            params: { dominio: dominioVal! },
                            search: {
                              zonaId: prefillAvailability.zonaId,
                              servicioId: prefillAvailability.servicioId,
                              opcionId: "",
                              fecha: prefillAvailability.fecha,
                              orderId: String(orden.id),
                              preferHora: "",
                              ignoreAsignacionId: ""
                            },
                          })
                        }
                      >
                        Crear otra asignación
                      </Button>
                    </HStack>
                  </Flex>
                )}

                {/* Historial */}
                <Box w="full" pt={2}>
                  <Table.Root>
                    <Table.Header>
                      <Table.Row>
                        <Table.ColumnHeader>Fecha</Table.ColumnHeader>
                        <Table.ColumnHeader>Hora</Table.ColumnHeader>
                        <Table.ColumnHeader>Zona</Table.ColumnHeader>
                        <Table.ColumnHeader>Estado</Table.ColumnHeader>
                        <Table.ColumnHeader>Acciones</Table.ColumnHeader>
                      </Table.Row>
                    </Table.Header>
                    <Table.Body>
                      {asignacionesParaTabla.map((a: any) => (
                        <Table.Row key={a.id}>
                          <Table.Cell>{a.fecha}</Table.Cell>
                          <Table.Cell>{String(a.hora_inicio ?? "").slice(0, 5)}</Table.Cell>
                          <Table.Cell>{zonaNombre(a.zona_id)}</Table.Cell>
                          <Table.Cell>
                            <Box
                              px={2}
                              py={1}
                              bg={confirmacionColors[a.estado_confirmacion ?? ""] ?? "gray.100"}
                              border="1px solid"
                              borderColor="gray.300"
                              borderRadius="md"
                              boxShadow="xs"
                              fontSize="xs"
                              fontWeight="semibold"
                              display="inline-block"
                              minW="84px"
                              textAlign="center"
                            >
                              {capitalize(a.estado_confirmacion ?? "—")}
                            </Box>
                          </Table.Cell>
                          <Table.Cell>
                            <HStack gap={2}>
                              <Button
                                size="xs"
                                variant="subtle"
                                onClick={() =>
                                  navigate({
                                    to: "/$dominio/planning/new",
                                    params: { dominio: dominioVal! },
                                    search: { asignacionId: String(a.id) },
                                  })
                                }
                              >
                                Editar
                              </Button>
                              <Button
                                size="xs"
                                variant="subtle"
                                colorPalette="red"
                                onClick={() => eliminarAsignacion.mutate(String(a.id))}
                              >
                                Eliminar
                              </Button>
                            </HStack>
                          </Table.Cell>
                        </Table.Row>
                      ))}
                    </Table.Body>
                  </Table.Root>
                </Box>
              </VStack>
            )}
          </Panel>
        </Tabs.Content>

        {/* --- TAB: SERVICIOS --- */}
        <Tabs.Content value="servicios">
          <Panel
            title="Servicios de la orden"
            right={<Button size="sm" onClick={openAdd}>Añadir servicio</Button>}
          >
            <Table.Root>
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
                {(orden.detalles ?? []).map((d: any) => {
                  const info = servicioInfo(String(d.servicio_id))
                  return (
                    <Table.Row key={d.id}>
                      <Table.Cell>
                        <VStack align="start" gap={0}>
                          <Text fontWeight="semibold" fontSize="sm">
                            {info?.nombre}
                          </Text>

                          {/* Descripción general del servicio (catálogo) */}
                          {info?.descripcion && (
                            <Text fontSize="xs" color="gray.600">
                              {info.descripcion}
                            </Text>
                          )}

                          {/* Datos de la opción aplicada (nombre y recurrencia) */}
                          {(() => {
                            const opt = opcionDeDetalle(d)
                            if (opt) {
                              return (
                                <VStack align="start" gap={0}>
                                  <Text fontSize="xs" color="gray.600">
                                    Opción: {opt.descripcion ?? opt.nombre ?? String(opt.id).slice(0, 6)}
                                  </Text>
                                  {Number(opt.repetir_cada ?? 0) > 0 && (
                                    <Text fontSize="xs" color="fg.muted">
                                      {opcionRepTextRobusto(opt)}
                                    </Text>
                                  )}
                                </VStack>
                              )
                            }
                            const oid = opcionIdFromDetalle(d)
                            if (oid) {
                              return (
                                <Text fontSize="xs" color="gray.600">
                                  Opción: {oid.slice(0, 6)}
                                </Text>
                              )
                            }
                            return null
                          })()}
                        </VStack>
                      </Table.Cell>
                      <Table.Cell>{d.descripcion ?? "—"}</Table.Cell>
                      <Table.Cell textAlign="right">{d.cantidad}</Table.Cell>
                      <Table.Cell textAlign="right">{money(d.precio_unitario)}</Table.Cell>
                      <Table.Cell textAlign="right">{money(d.total)}</Table.Cell>
                      <Table.Cell textAlign="right">
                        <HStack justify="end" gap={2}>
                          <Button size="xs" variant="subtle" onClick={() => openEdit(d)}>
                            Editar
                          </Button>
                          <Button
                            size="xs"
                            variant="subtle"
                            colorPalette="red"
                            onClick={() => removeLinea.mutate(String(d.id))}
                          >
                            Eliminar
                          </Button>
                        </HStack>
                      </Table.Cell>
                    </Table.Row>
                  )
                })}
              </Table.Body>
            </Table.Root>
          </Panel>
        </Tabs.Content>

      </Tabs.Root>

      {/* Modal Añadir servicio */}
      <Dialog.Root open={isAddOpen} onOpenChange={(details: any) => setIsAddOpen(!!details.open)}>
        <Dialog.Backdrop />
        <Dialog.Positioner>
          <Dialog.Content>
            <Dialog.Header>
              <Dialog.Title>Añadir servicio</Dialog.Title>
            </Dialog.Header>
            <Dialog.Body>
              <VStack align="stretch" gap={3}>
                <CSelect value={nuevoServicioId} onChange={(e) => setNuevoServicioId(e.target.value)}>
                  <option value="">— Seleccionar —</option>
                  {(serviciosActivos ?? []).map((s: any) => (
                    <option key={s.id} value={s.id}>{s.nombre}</option>
                  ))}
                  {serviciosActivos.length === 0 && (
                    <option value="" disabled>No hay servicios activos</option>
                  )}
                </CSelect>
                {/* Si el servicio tiene opciones, exigir elegir una */}
                {opciones.length > 0 && (
                  <>
                    <CSelect value={opcionId} onChange={(e) => setOpcionId(e.target.value)}>
                      <option value="">— Seleccionar opción/tramo —</option>
                      {opciones.map((o: any) => (
                        <option key={o.id} value={o.id}>
                          {o.descripcion ?? o.nombre ?? o.id}
                          {o?.activo === false ? " · (inactiva)" : ""}
                        </option>
                      ))}
                    </CSelect>

                    {/* Texto informativo de recurrencia */}
                    {(() => {
                      const sel = (opciones ?? []).find((o: any) => String(o.id) === opcionId)
                      return sel && opcionRepText(sel) ? (
                        <Text fontSize="xs" color="fg.muted">
                          {opcionRepText(sel)}
                        </Text>
                      ) : null
                    })()}
                  </>
                )}

                <Input
                  placeholder="Detalles (m², habitaciones, BTU, etc.)"
                  value={descripcion}
                  onChange={(e) => setDescripcion(e.target.value)}
                />

                <HStack>
                  <Input
                    type="number"
                    min={1}
                    step={1}
                    value={cantidad}
                    onChange={(e) => setCantidad(Number(e.target.value))}
                    maxW="140px"
                    aria-label="Cantidad"
                  />
                  <Input
                    type="number"
                    min={0}
                    step="0.01"
                    value={Number.isFinite(precioUnitario) ? precioUnitario : 0}
                    onChange={(e) => setPrecioUnitario(parseFloat(e.target.value))}
                    maxW="180px"
                    aria-label="Precio unitario"
                    placeholder="Precio unitario"
                  />
                  <Text flex="1" textAlign="right">
                    <b>Total:</b> {money(totalLinea)}
                  </Text>
                </HStack>
              </VStack>
            </Dialog.Body>
            <Dialog.Footer>
              <HStack justify="end" w="full" gap={2}>
                <Button variant="subtle" onClick={closeAdd}>Cancelar</Button>
                <Button onClick={() => addLinea.mutate()} disabled={!nuevoServicioId || (opciones.length > 0 && !opcionId)}
                >Añadir
                </Button>
              </HStack>
            </Dialog.Footer>
            <Dialog.CloseTrigger />
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>

      {/* Modal Editar servicio */}
      {editLinea && (
        <Dialog.Root open={!!editLinea} onOpenChange={(d: any) => !d.open && closeEdit()}>
          <Dialog.Backdrop />
          <Dialog.Positioner>
            <Dialog.Content>
              <Dialog.Header>
                <Dialog.Title>Editar servicio</Dialog.Title>
              </Dialog.Header>
              <Dialog.Body>
                <VStack align="stretch" gap={3}>
                  <Text fontSize="sm" color="gray.600">
                    {servicioInfo(String(editLinea.servicio_id))?.nombre}
                  </Text>

                  {/* Selector de opción si el servicio tiene opciones */}
                  {editOpciones.length > 0 && (
                    <>
                      <CSelect
                        value={editOpcionId}
                        onChange={(e) => setEditOpcionId(e.target.value)}
                      >
                        <option value="">— Seleccionar opción/tramo —</option>
                        {editOpciones.map((o: any) => (
                          <option key={String(o.id)} value={String(o.id)}>
                            {o.descripcion ?? o.nombre ?? o.id}
                            {o?.activo === false ? " · (inactiva)" : ""}
                          </option>
                        ))}
                      </CSelect>

                      {/* Texto informativo de recurrencia */}
                      {(() => {
                        const sel = (editOpciones ?? []).find((o: any) => String(o.id) === editOpcionId)
                        const rep = Number(sel?.repetir_cada ?? 0) || 0
                        return rep > 0 ? (
                          <Text fontSize="xs" color="fg.muted">
                            Repite (opción): cada {rep} día(s)
                          </Text>
                        ) : null
                      })()}
                    </>
                  )}

                  <Input
                    value={editLinea.descripcion ?? ""}
                    onChange={(e) =>
                      setEditLinea((p: any) => ({ ...p, descripcion: e.target.value }))
                    }
                    placeholder="Detalles (m², habitaciones, BTU, etc.)"
                  />

                  <HStack>
                    <Input
                      type="number"
                      min={1}
                      step={1}
                      value={editLinea.cantidad ?? 1}
                      onChange={(e) =>
                        setEditLinea((p: any) => ({ ...p, cantidad: Number(e.target.value) }))
                      }
                      maxW="140px"
                    />
                    <Input
                      type="number"
                      min={0}
                      step="0.01"
                      value={editLinea.precio_unitario ?? 0}
                      onChange={(e) =>
                        setEditLinea((p: any) => ({ ...p, precio_unitario: parseFloat(e.target.value) }))
                      }
                      maxW="180px"
                      placeholder="Precio unitario"
                    />
                    <Text flex="1" textAlign="right">
                      <b>Total:</b>{" "}
                      {money(
                        calcTotal(
                          Number(editLinea.cantidad ?? 1),
                          Number(editLinea.precio_unitario ?? 0)
                        )
                      )}
                    </Text>
                  </HStack>
                </VStack>
              </Dialog.Body>
              <Dialog.Footer>
                <HStack justify="end" w="full" gap={2}>
                  <Button variant="subtle" onClick={closeEdit}>Cancelar</Button>
                  <Button
                    onClick={() =>
                      updateLinea.mutate({
                        descripcion: editLinea.descripcion ?? "",
                        cantidad: Number(editLinea.cantidad ?? 1),
                        precio_unitario: Number(editLinea.precio_unitario ?? 0),
                        total: calcTotal(
                          Number(editLinea.cantidad ?? 1),
                          Number(editLinea.precio_unitario ?? 0)
                        ),
                        // enviamos siempre la opción seleccionada si hay selector
                        ...(editOpciones.length > 0 ? { opcion_servicio_id: editOpcionId } : {}),
                      })
                    }
                  >
                    Guardar
                  </Button>
                </HStack>
              </Dialog.Footer>
              <Dialog.CloseTrigger />
            </Dialog.Content>
          </Dialog.Positioner>
        </Dialog.Root>
      )}

      {/* Modal: asignar responsable (recurso persona) */}
      <Dialog.Root open={assignRespOpen} onOpenChange={(d: any) => setAssignRespOpen(!!d.open)}>
        <Dialog.Backdrop />
        <Dialog.Positioner>
          <Dialog.Content>
            <Dialog.Header>
              <Dialog.Title>Asignar responsable</Dialog.Title>
            </Dialog.Header>
            <Dialog.Body>
              {recursosPersona.length === 0 ? (
                <Text fontSize="sm" color="fg.muted">
                  No hay recursos marcados como persona. Crea uno en el módulo de Recursos.
                </Text>
              ) : (
                <VStack align="stretch" gap={3}>
                  <Text fontSize="sm" color="fg.muted">
                    Selecciona el recurso que será responsable de esta orden. Se actualizará la orden
                    y se enviará por WhatsApp el QR de acceso al teléfono configurado.
                  </Text>
                  <CSelect
                    value={selectedResponsableId}
                    onChange={(e) => setSelectedResponsableId(e.target.value)}
                  >
                    <option value="">— Seleccionar responsable —</option>
                    {recursosPersona.map((r: any) => (
                      <option key={String(r.id)} value={String(r.id)}>
                        {r.nombre}
                        {r.telefono ? ` · ${r.telefono}` : ""}
                      </option>
                    ))}
                  </CSelect>
                  {(() => {
                    const sel = recursosPersona.find(
                      (r: any) => String(r.id) === selectedResponsableId
                    )
                    if (!sel) return null
                    return (
                      <Box fontSize="sm" color="fg.muted">
                        <Text>
                          Teléfono WhatsApp:{" "}
                          <Text as="span" fontWeight="medium">
                            {sel.telefono || "—"}
                          </Text>
                        </Text>
                      </Box>
                    )
                  })()}
                </VStack>
              )}
            </Dialog.Body>
            <Dialog.Footer>
              <HStack justify="end" w="full" gap={2}>
                <Button variant="subtle" onClick={() => setAssignRespOpen(false)}>
                  Cancelar
                </Button>
                <Button
                  onClick={() => asignarResponsable.mutate(selectedResponsableId)}
                  disabled={
                    !selectedResponsableId ||
                    asignarResponsable.isPending ||
                    recursosPersona.length === 0
                  }
                >
                  Guardar y enviar WhatsApp
                </Button>
              </HStack>
            </Dialog.Footer>
            <Dialog.CloseTrigger />
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>

      {/* Modal: enviar QR al operador */}
      <Dialog.Root open={sendQrOpen} onOpenChange={(d: any) => setSendQrOpen(!!d.open)}>
        <Dialog.Backdrop />
        <Dialog.Positioner>
          <Dialog.Content>
            <Dialog.Header>
              <Dialog.Title>Enviar QR al operador</Dialog.Title>
            </Dialog.Header>
            <Dialog.Body>
              <VStack align="stretch" gap={3}>
                <Text fontSize="sm" color="fg.muted">
                  Introduce el número de teléfono del operador de campo. Se le enviará por WhatsApp
                  un enlace para que pueda mostrar el código QR de acceso al cliente.
                </Text>
                <Input
                  placeholder="Teléfono del operador"
                  value={operadorTelefono}
                  onChange={(e) => setOperadorTelefono(e.target.value)}
                />
              </VStack>
            </Dialog.Body>
            <Dialog.Footer>
              <HStack justify="end" w="full" gap={2}>
                <Button variant="subtle" onClick={() => setSendQrOpen(false)}>
                  Cancelar
                </Button>
                <Button
                  onClick={() => enviarQrOperador.mutate(operadorTelefono)}
                  disabled={!operadorTelefono || enviarQrOperador.isPending}
                >
                  Enviar QR operador
                </Button>
              </HStack>
            </Dialog.Footer>
            <Dialog.CloseTrigger />
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>

      {/* === Modal conflicto de validación (confirmar/finalizar) === */}
      {forceAsignacion && (
        <Dialog.Root open={forceDialogOpen} onOpenChange={(d: any) => setForceDialogOpen(!!d.open)}>
          <Dialog.Backdrop />
          <Dialog.Positioner>
            <Dialog.Content>
              <Dialog.Header>
                <Dialog.Title>
                  {forceMode === "confirmar" ? "Conflicto en la asignación" : "Finalizar con conflicto"}
                </Dialog.Title>
              </Dialog.Header>
              <Dialog.Body>
                <VStack align="stretch" gap={2}>
                  <Text>
                    La asignación seleccionada tiene <b>conflictos</b> y no está validada.
                  </Text>
                  <Box borderWidth="1px" borderRadius="md" p={3} bg="gray.50">
                    <Text fontSize="sm" whiteSpace="pre-wrap">
                      {conflictDescription(forceAsignacion)}
                    </Text>
                  </Box>
                  <Text fontSize="sm" color="fg.muted">
                    Puedes cancelar para corregir la asignación o continuar igualmente (se enviará con <code>?forzar=true</code>).
                  </Text>
                </VStack>
              </Dialog.Body>
              <Dialog.Footer>
                <HStack justify="end" w="full" gap={2}>
                  <Button variant="subtle" onClick={() => setForceDialogOpen(false)}>Cancelar</Button>
                  <Button
                    onClick={() => {
                      const a = forceAsignacion
                      setForceDialogOpen(false)
                      if (!a?.id) return
                      if (forceMode === "confirmar") {
                        cambiarEstado.mutate({ nuevo_estado: "confirmada", forzar: true }, {
                          onSuccess: () => confirmarPrimeraAsignacion.mutate({ a, force: true }),
                        })
                      } else {
                        cambiarEstado.mutate({ nuevo_estado: "finalizada", forzar: true }, {
                          onSuccess: () => resolverAsignacionActual.mutate({ a, force: true }),
                        })
                      }
                    }}
                    loading={cambiarEstado.isPending || confirmarPrimeraAsignacion.isPending || resolverAsignacionActual.isPending}
                  >
                    {forceMode === "confirmar" ? "Confirmar igualmente" : "Finalizar igualmente"}
                  </Button>
                </HStack>
              </Dialog.Footer>
              <Dialog.CloseTrigger />
            </Dialog.Content>
          </Dialog.Positioner>
        </Dialog.Root>
      )}
    </Container>
  )
}

export default OrderDetailPage
