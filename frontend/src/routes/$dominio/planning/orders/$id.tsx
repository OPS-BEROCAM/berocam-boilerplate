// =============================
// src/routes/$dominio/planning/orders/$id.tsx
// Detalle de una Orden: cabecera + servicios (CRUD) + asignación
// AUTO: al confirmar la orden, confirmar la PRIMERA asignación vinculada
// =============================

import { createRoute, useNavigate, redirect } from "@tanstack/react-router"
import { DominioLayoutRoute } from "../../_layout"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Box,
  Button,
  Container,
  Heading,
  HStack,
  Spinner,
  Text,
  Table,
  Tag,
  Input,
  VStack,
  Flex,
  chakra,
  Dialog,
  Tabs,
} from "@chakra-ui/react"
import {
  FiCheck,
  FiFlag,
  FiUserPlus,
  FiSend,
  FiXCircle,
  FiEdit2,
  FiTrash2,
  FiPlus,
  FiSave,
  FiX,
} from "react-icons/fi"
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
  type UserPublic,
} from "@/client"
import AssignmentModal from "../AssignmentModal"
import type { ReactNode } from "react"
import { useState, useMemo, useEffect } from "react"
import { useDominio } from "@/hooks/useDominio"
import useCustomToast from "@/hooks/useCustomToast"
import { useTranslation } from "react-i18next"
import {
  RouteTemplate,
  isRouteAllowedForRole,
  mapRawRole,
  getHomeRouteForRole,
} from "@/security/rolePermissions"

const CSelect = chakra("select")
type UUID = string
type TFn = (key: string, vars?: Record<string, any>) => string

export const DominioPlanningOrderDetailRoute = createRoute({
  path: "/planning/orders/$id",
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
    const qc = context.queryClient
    const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
    const role = mapRawRole(currentUser?.role_name)
    if (!isRouteAllowedForRole(role, RouteTemplate.PLANNING_ORDERS_ID)) {
      const to = getHomeRouteForRole(role)
      throw redirect({
        to,
        params: { dominio: params.dominio },
        replace: true,
      })
    }
  },
  component: OrderDetailPage,
})

const money = (n?: number) =>
  typeof n === "number" && isFinite(n)
    ? n.toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })
    : "0.00"

const calcTotal = (cantidad: number, unit: number) =>
  Number.isFinite(cantidad) && Number.isFinite(unit)
    ? +(cantidad * unit).toFixed(2)
    : 0

// Texto de recurrencia (añadir servicio)
const opcionRepText = (o?: any, t?: TFn) => {
  if (!o || !t) return ""
  const rep = Number(o?.repetir_cada ?? 0) || 0
  return rep > 0
    ? t("planningOrdersId.dialogs.addService.recurrenceText", { days: rep })
    : ""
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

// Recurrencia robusta (tabla servicios)
const opcionRepTextRobusto = (o?: any, t?: TFn) => {
  if (!o || !t) return ""
  const rep = Number(o?.repetir_cada ?? o?.repite_cada ?? 0) || 0
  return rep > 0
    ? t("planningOrdersId.dialogs.addService.recurrenceText", { days: rep })
    : ""
}

// === helpers de color y formateo (como en dashboard) ===
const confirmacionColors: Record<string, string> = {
  pendiente: "#fef3c7", // ámbar claro
  confirmado: "#d1fae5", // verde claro
  realizado: "#e0e7ff", // índigo claro
}

const dashboardCardColors = {
  pending: confirmacionColors.pendiente,
  withTeam: "#d1fae5",
  withoutTeam: "#fee2e2",
  done: confirmacionColors.realizado,
  new: "#e0f2fe",
  cancelled: "#fee2e2",
} as const

type DashboardIndicatorKey = keyof typeof dashboardCardColors

const capitalize = (s?: string) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "")

function Panel({
  title,
  right,
  children,
}: {
  title: string | ReactNode
  right?: ReactNode
  children: ReactNode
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
 * Formato: tipo_cuenta/nombre + (Persona -> apellido_1 apellido_2) | (Empresa -> numero_documento)
 */
const cuentaFacturacionParts = (c?: any) => {
  if (!c) return { tipo: "", nombre: "—", extra: "" }
  const tipo = String(c?.tipo_cuenta ?? "").trim()
  const nombre = String(c?.nombre ?? "").trim() || "-"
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
  const calleNum = [
    d?.calle,
    d?.numero_calle != null && d?.numero_calle !== "" ? String(d.numero_calle) : "",
  ]
    .filter(Boolean)
    .join(" ")
  const parts = [calleNum, d?.referencia, d?.sector, d?.poblacion, d?.provincia, d?.codigo_postal]
    .map((x) => (x ?? "").toString().trim())
    .filter(Boolean)
  return parts.length ? parts.join(", ") : String(d?.etiqueta ?? "").trim() || "—"
}

// === descripción de conflicto con fallback traducido ===
const conflictDescription = (a: any, t: TFn) => {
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
  return str || t("planningOrdersId.dialogs.conflict.fallbackDescription")
}

function OrderDetailPage() {
  const { id } = DominioPlanningOrderDetailRoute.useParams()
  const navigate = useNavigate()
  const dominioVal = useDominio()
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { t } = useTranslation("$dominio")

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

  const isActive = (v: any) => v === true || v === 1 || v === "1" || v === "true"

  // Solo servicios activos para el selector del modal "Añadir servicio"
  const serviciosActivos = useMemo(
    () => (servicios ?? []).filter((s: any) => isActive((s as any)?.activo)),
    [servicios],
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
      const direct = Svc.asignacionesListarPorOrden ?? Svc.listarPorOrden ?? null
      if (!direct) {
        throw new Error("No existe endpoint para listar asignaciones por orden_id")
      }
      return (await direct(id)) ?? []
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
    const todayStr = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(
      d.getDate(),
    ).padStart(2, "0")}`
    const now = Date.now()

    const delDia = sortedAsignaciones.filter((a) => String(a.fecha) === todayStr)
    if (delDia.length) {
      return delDia.reduce((best, a) => {
        const delta = Math.abs(toTS(a) - now)
        const bestDelta = Math.abs(toTS(best) - now)
        return delta < bestDelta ? a : best
      }, delDia[0])
    }

    const futuras = sortedAsignaciones.filter((a) => toTS(a) >= now)
    return futuras[0] ?? sortedAsignaciones[0] ?? null
  }, [sortedAsignaciones])

  // Poner la asignación visible al principio
  const asignacionesParaTabla = useMemo(() => {
    if (!sortedAsignaciones.length) return []
    if (!asignacionActual) return sortedAsignaciones
    const idActual = String(asignacionActual.id)
    const resto = sortedAsignaciones.filter((a) => String(a.id) !== idActual)
    return [asignacionActual, ...resto]
  }, [sortedAsignaciones, asignacionActual])

  const estadoConfirmacion = useMemo(() => {
    const statusRank: Record<string, number> = {
      pendiente: 0,
      confirmado: 1,
      realizado: 2,
    }
    let estado: string | null = null
    let estadoRank = Number.POSITIVE_INFINITY

    ;(asignaciones ?? []).forEach((a: any) => {
      const valor = a?.estado_confirmacion
      if (valor && statusRank[valor] !== undefined && statusRank[valor] < estadoRank) {
        estadoRank = statusRank[valor]
        estado = String(valor)
      }
    })

    return estado
  }, [asignaciones])

  const orderIndicatorKey = useMemo<DashboardIndicatorKey | null>(() => {
    if (!orden) return null
    const hasEquipo = Boolean((orden as any)?.responsable_recurso_id)
    if (orden.estado === "cancelada") return "cancelled"
    if (estadoConfirmacion === "realizado") return "done"
    if (estadoConfirmacion === "pendiente") return "pending"
    if (estadoConfirmacion === "confirmado") {
      return hasEquipo ? "withTeam" : "withoutTeam"
    }
    const created = String(orden.fecha_creacion ?? "").slice(0, 10)
    const today = new Date().toISOString().slice(0, 10)
    if (created && created === today) return "new"
    return null
  }, [orden, estadoConfirmacion])

  const servicioInfo = useMemo(() => {
    const m = new Map<string, { nombre: string; descripcion?: string }>()
    ;(servicios ?? []).forEach((s: any) =>
      m.set(String(s.id), { nombre: s.nombre, descripcion: (s as any)?.descripcion ?? "" }),
    )
    return (sid?: string) =>
      sid ? m.get(String(sid)) ?? { nombre: String(sid).slice(0, 6), descripcion: "" } : undefined
  }, [servicios])

  const prefillAvailability = useMemo(() => {
    const detalles = ((orden as any)?.detalles ?? []) as Array<{ servicio_id: string }>
    const servicioId =
      (asignacionActual &&
        asignacionActual.tipo_servicio_id &&
        String(asignacionActual.tipo_servicio_id)) ||
      (detalles[0] && String(detalles[0].servicio_id)) ||
      ""
    const zonaId = (asignacionActual && asignacionActual.zona_id && String(asignacionActual.zona_id)) || ""
    const fecha = (asignacionActual && asignacionActual.fecha) || new Date().toISOString().slice(0, 10)
    return { zonaId, servicioId, fecha }
  }, [asignacionActual, orden])

  // --- Recursos tipo "persona" y responsable actual ---
  const recursosPersona = useMemo(() => {
    const zonaObjetivo =
      (asignacionActual && asignacionActual.zona_id && String(asignacionActual.zona_id)) ||
      (orden as any)?.detalles?.[0]?.zona_id ||
      ""
    return (recursos ?? []).filter((r: any) => {
      if (!(r as any).es_persona) return false
      if (zonaObjetivo && String((r as any).zona_id) !== zonaObjetivo) return false
      return true
    })
  }, [recursos, asignacionActual, orden])

  const responsableRecursoId = (orden as any)?.responsable_recurso_id
    ? String((orden as any).responsable_recurso_id)
    : ""

  const recursoResponsable = useMemo(() => {
    if (!responsableRecursoId) return null
    return (
      (recursosPersona as any[]).find((r: any) => String(r.id) === responsableRecursoId) ?? null
    )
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
        const data = await (OpcionesServicioService as any).opcionesServicioListarOpcionesPorServicio(
          nuevoServicioId,
        )
        if (!cancel) setOpciones(Array.isArray(data) ? data : [])
      } catch {
        if (!cancel) setOpciones([])
      }
    })()

    return () => {
      cancel = true
    }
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
      showSuccessToast(t("planningOrdersId.toasts.serviceAdded"))
      qc.invalidateQueries({ queryKey: ["orden", id] })
      closeAdd()
    },
    onError: () => showErrorToast(t("planningOrdersId.toasts.serviceAddError")),
  })

  const removeLinea = useMutation({
    mutationFn: (detalleId: UUID) =>
      DetalleOrdenServicioService.detalleOrdenServicioEliminarDetalleOrdenServicio(detalleId),
    onSuccess: () => {
      showSuccessToast(t("planningOrdersId.toasts.serviceRemoved"))
      qc.invalidateQueries({ queryKey: ["orden", id] })
    },
    onError: () => showErrorToast(t("planningOrdersId.toasts.serviceRemoveError")),
  })

  // === modal para conflicto de validación ===
  const [forceDialogOpen, setForceDialogOpen] = useState(false)
  const [forceAsignacion, setForceAsignacion] = useState<any | null>(null)
  const [forceMode, setForceMode] = useState<"confirmar" | "finalizar">("confirmar")
  const [editAsignacionOpen, setEditAsignacionOpen] = useState(false)

  const confirmarPrimeraAsignacion = useMutation({
    mutationKey: ["confirmar-primera-asignacion", id],
    mutationFn: async (input: { a: any; force?: boolean }) => {
      const a = input.a
      const opcionServicioId =
        a?.opcion_servicio_id ?? a?.opcion_servicio?.id ?? a?.opcion?.id ?? null
      const payload: any = {
        zona_id: a.zona_id,
        tipo_servicio_id: a.tipo_servicio_id,
        opcion_servicio_id: opcionServicioId,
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
        input.force === true, // <- clave: forzar va en QUERY
      )
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
      qc.invalidateQueries({ queryKey: ["orden", id] })
      showSuccessToast(t("planningOrdersId.toasts.assignmentConfirmed"))
    },
    onError: (err: any, input: any) => {
      if (err?.status === 409) {
        const detail = err?.body?.detail || err?.message || ""
        setForceAsignacion({
          ...(input?.a ?? {}),
          ...(detail ? { validacion_mensaje: detail } : {}),
        })
        setForceMode("confirmar")
        setForceDialogOpen(true)
        return
      }
      showErrorToast(t("planningOrdersId.toasts.assignmentConfirmError"))
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
      qc.invalidateQueries({ queryKey: ["orden", id] })
    },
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
    const firstPersona = (recursosPersona[0] as any)?.id ? String((recursosPersona[0] as any).id) : ""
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
        showErrorToast(data.detail || t("planningOrdersId.toasts.responsibleAssignPartialError"))
      } else {
        showSuccessToast(t("planningOrdersId.toasts.responsibleAssigned"))
        setAssignRespOpen(false)
      }
      qc.invalidateQueries({ queryKey: ["orden", id] })
    },
    onError: (err: any) => {
      showErrorToast((err?.body as any)?.detail || t("planningOrdersId.toasts.responsibleAssignError"))
    },
  })

  // === Finalizar (resolver) con soporte de ?forzar= ===
  const resolverAsignacionActual = useMutation({
    mutationKey: ["resolver-asignacion-actual", id],
    mutationFn: async (input: { a: any; force?: boolean }) => {
      const a = input.a
      const opcionServicioId =
        a?.opcion_servicio_id ?? a?.opcion_servicio?.id ?? a?.opcion?.id ?? null
      const payload: ServicioAsignadoUpdate = {
        zona_id: a.zona_id,
        tipo_servicio_id: a.tipo_servicio_id,
        opcion_servicio_id: opcionServicioId,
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
        input.force === true, // <- clave: forzar va en QUERY
      )
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
      qc.invalidateQueries({ queryKey: ["orden", id] })
      showSuccessToast(t("planningOrdersId.toasts.assignmentResolved"))
    },
    onError: (err: any, input: any) => {
      if (err?.status === 409) {
        const detail = err?.body?.detail || err?.message || ""
        setForceAsignacion({
          ...(input?.a ?? {}),
          ...(detail ? { validacion_mensaje: detail } : {}),
        })
        setForceMode("finalizar")
        setForceDialogOpen(true)
        return
      }
      showErrorToast(t("planningOrdersId.toasts.assignmentResolveError"))
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
      qc.invalidateQueries({ queryKey: ["orden", id] })
    },
  })

  const enviarQrOperador = useMutation({
    mutationKey: ["enviar-qr-operador", id],
    mutationFn: async (telefono: string) =>
      (OrdenServicioService as any).ordenServicioEnviarQrOperador(id, { telefono }),
    onSuccess: (data) => {
      if (data.ok) {
        showSuccessToast(t("planningOrdersId.toasts.qrSent"))
        setSendQrOpen(false)
        setOperadorTelefono("")
      } else {
        showErrorToast(data.detail || t("planningOrdersId.toasts.qrSendPartialError"))
      }
    },
    onError: (err: any) => {
      showErrorToast((err?.body as any)?.detail || t("planningOrdersId.toasts.qrSendError"))
    },
  })

  const cambiarEstado = useMutation({
    mutationFn: (arg: string | { nuevo_estado: string; forzar?: boolean }) => {
      const payload = typeof arg === "string" ? { nuevo_estado: arg } : arg
      return OrdenServicioService.ordenServicioCambiarEstadoOrden(id, payload as any)
    },
    onSuccess: () => {
      showSuccessToast(t("planningOrdersId.toasts.stateUpdated"))
      qc.invalidateQueries({ queryKey: ["orden", id] })
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
    },
    onError: () => showErrorToast(t("planningOrdersId.toasts.stateUpdateError")),
  })

  const eliminarAsignacion = useMutation({
    mutationFn: (asignacionId: UUID) => AsignacionesService.asignacionesEliminarAsignacion(asignacionId),
    onSuccess: () => {
      showSuccessToast(t("planningOrdersId.toasts.assignmentDeleted"))
      qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
      qc.invalidateQueries({ queryKey: ["orden", id] })
    },
    onError: () => showErrorToast(t("planningOrdersId.toasts.assignmentDeleteError")),
  })

  // ------ Editar línea (detalle) ------
  const [editLinea, setEditLinea] = useState<any | null>(null)

  // Estados para edición de opción
  const [editOpciones, setEditOpciones] = useState<any[]>([])
  const [editOpcionId, setEditOpcionId] = useState<string>("")

  const openEdit = (d: any) => {
    setEditLinea({ ...d })
    setEditOpciones([])
    const initialOpt = d?.opcion_servicio_id ?? (d?.opcion_servicio ? d.opcion_servicio.id : null)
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
        const data = await (OpcionesServicioService as any).opcionesServicioListarOpcionesPorServicio(sid)
        if (!cancel) setEditOpciones(Array.isArray(data) ? data : [])
      } catch {
        if (!cancel) setEditOpciones([])
      }
    })()
    return () => {
      cancel = true
    }
  }, [editLinea?.servicio_id])

  const updateLinea = useMutation({
    mutationFn: async (payload: any) =>
      DetalleOrdenServicioService.detalleOrdenServicioActualizarDetalleOrdenServicio(String(editLinea.id), payload),
    onSuccess: () => {
      showSuccessToast(t("planningOrdersId.toasts.lineUpdated"))
      qc.invalidateQueries({ queryKey: ["orden", id] })
      closeEdit()
    },
    onError: () => showErrorToast(t("planningOrdersId.toasts.lineUpdateError")),
  })

  // === Cache local de opciones por id para mostrar nombre/recurrencia en la tabla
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
              .map((d) => d?.servicio_id)
              .filter(Boolean)
              .map(String),
          ),
        )
        const listByService = await Promise.all(
          servicioIds.map((sid) =>
            (OpcionesServicioService as any).opcionesServicioListarOpcionesPorServicio(sid).catch(() => []),
          ),
        )
        const map = new Map<string, any>()
        listByService.forEach((arr) => {
          ;(arr ?? []).forEach((opt: any) => {
            if (opt?.id) map.set(String(opt.id), opt)
          })
        })
        if (!cancel) setOpcionesById(map)
      } catch {
        if (!cancel) setOpcionesById(new Map())
      }
    })()
    return () => {
      cancel = true
    }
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
        <Heading size="md">{t("planningOrdersId.notFound")}</Heading>
      </Container>
    )
  }

  const cf = cuentaFacturacionParts((orden as any)?.cuenta)

  const orderIndicatorTitle = orderIndicatorKey
    ? t(`planningDashboard.cards.${orderIndicatorKey}.title`)
    : "—"
  const orderIndicatorColor = orderIndicatorKey
    ? dashboardCardColors[orderIndicatorKey]
    : "gray.100"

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
            <Heading size="lg" mb={1}>
              {`Orden ${orden.codigo}`}
            </Heading>
            <Text color="fg.muted">
              <Text as="span" textDecoration="underline">
                {t("planningOrdersId.header.billingAccountLabel")}
              </Text>{" "}
              {cf.tipoCuenta ? (
                <>
                  <Text as="span" fontWeight="bold">
                    {cf.tipoCuenta}
                  </Text>
                  {` - ${cf.nombre}${cf.extra ? ` ${cf.extra}` : ""}`}
                </>
              ) : (
                `${cf.nombre}${cf.extra ? ` ${cf.extra}` : ""}`
              )}
              <br />
              <Text as="span" textDecoration="underline">
                {t("planningOrdersId.header.addressLabel")}
              </Text>
              {`: ${formatDireccion((orden as any)?.direccion)}`}
              <br />
              <Text as="span" textDecoration="underline">
                {t("planningOrdersId.header.responsibleLabel")}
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
          <Box
            borderWidth="1px"
            borderRadius="lg"
            bg="white"
            p={3}
            flexShrink={0}
            alignSelf={{ base: "stretch", md: "flex-start" }}
          >
            <HStack gap={6} align="center">
              {/* === Estado de la orden con color === */}
              <Box
                px={2}
                py={1}
                bg={orderIndicatorColor}
                border="1px solid"
                borderColor="gray.300"
                borderRadius="md"
                boxShadow="xs"
                fontSize="xs"
                fontWeight="semibold"
                minW="140px"
                textAlign="center"
              >
                {t("planningOrdersId.status.label")}: {orderIndicatorTitle}
              </Box>

              <HStack gap={2}>
                <Button
                  size="sm"
                  onClick={() => {
                    const visible = asignacionActual
                    if (!visible?.id) return
                    if (visible?.estado_validacion === "conflicto") {
                      setForceAsignacion(visible)
                      setForceMode("confirmar")
                      setForceDialogOpen(true)
                      return
                    }
                    confirmarPrimeraAsignacion.mutate(
                      { a: visible },
                      {
                        onSuccess: () => {
                          cambiarEstado.mutate("confirmada")
                        },
                      },
                    )
                  }}
                  disabled={cambiarEstado.isPending || confirmarPrimeraAsignacion.isPending}
                  gap={2}
                >
                  <FiCheck />
                  {t("planningOrdersId.headerActions.confirm")}
                </Button>

                <Button
                  size="sm"
                  onClick={() => {
                    const visible = asignacionActual
                    if (!visible?.id) return
                    if (visible?.estado_validacion === "conflicto") {
                      setForceAsignacion(visible)
                      setForceMode("finalizar")
                      setForceDialogOpen(true)
                      return
                    }
                    resolverAsignacionActual.mutate(
                      { a: visible, force: false },
                      {
                        onSuccess: () => {
                          cambiarEstado.mutate("finalizada")
                        },
                      },
                    )
                  }}
                  disabled={cambiarEstado.isPending || resolverAsignacionActual.isPending}
                  gap={2}
                >
                  <FiFlag />
                  {t("planningOrdersId.headerActions.finish")}
                </Button>

                {/* Asignar responsable (recurso persona) */}
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setAssignRespOpen(true)}
                  disabled={recursosPersona.length === 0 || asignarResponsable.isPending}
                  gap={2}
                >
                  <FiUserPlus />
                  {t("planningOrdersId.headerActions.assignResponsible")}
                </Button>

                {/* Enviar QR al operador */}
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setSendQrOpen(true)}
                  disabled={!asignacionActual || enviarQrOperador.isPending}
                  gap={2}
                >
                  <FiSend />
                  {t("planningOrdersId.headerActions.sendOperatorQr")}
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
                                AsignacionesService.asignacionesEliminarAsignacion(String(a.id)),
                              ),
                            )
                          } finally {
                            qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
                            qc.invalidateQueries({ queryKey: ["orden", id] })
                          }
                        },
                      },
                    )
                  }
                  disabled={cambiarEstado.isPending}
                  gap={2}
                >
                  <FiXCircle />
                  {t("planningOrdersId.headerActions.cancelOrder")}
                </Button>
              </HStack>
            </HStack>
          </Box>
        </Flex>
      </Box>

      <Tabs.Root defaultValue="asignacion" variant="subtle">
        <Tabs.List>
          <Tabs.Trigger value="asignacion">{t("planningOrdersId.tabs.assignment")}</Tabs.Trigger>
          <Tabs.Trigger value="servicios">{t("planningOrdersId.tabs.services")}</Tabs.Trigger>
        </Tabs.List>

        {/* --- TAB: ASIGNACIÓN --- */}
        <Tabs.Content value="asignacion">
          <Panel title={t("planningOrdersId.assignmentPanel.title")}>
            {fetchingAsignaciones ? (
              <Spinner />
            ) : (asignaciones ?? []).length === 0 ? (
              <VStack align="start" gap={3}>
                <Text>{t("planningOrdersId.assignmentPanel.empty")}</Text>
                <Button
                  onClick={() =>
                    navigate({
                      to: "/$dominio/planning/new",
                      params: { dominio: dominioVal! },
                      search: { orderId: String(orden.id) },
                    })
                  }
                  gap={2}
                >
                  <FiPlus />
                  {t("planningOrdersId.assignmentPanel.requestAssignment")}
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
                      <Tag.Root>
                        <Tag.Label>
                          {t("planningOrdersId.assignmentPanel.tags.date")}: {asignacionActual.fecha}
                        </Tag.Label>
                      </Tag.Root>
                      <Tag.Root>
                        <Tag.Label>
                          {t("planningOrdersId.assignmentPanel.tags.time")}:{" "}
                          {String(asignacionActual.hora_inicio ?? "").slice(0, 5)}
                        </Tag.Label>
                      </Tag.Root>
                      {"duracion_total" in asignacionActual && (
                        <Tag.Root>
                          <Tag.Label>
                            {t("planningOrdersId.assignmentPanel.tags.duration")}:{" "}
                            {asignacionActual.duracion_total}{" "}
                            {t("planningOrdersId.assignmentPanel.tags.durationUnitMinutes")}
                          </Tag.Label>
                        </Tag.Root>
                      )}
                      {"estado_confirmacion" in asignacionActual && (
                        <Box
                          px={2}
                          py={1}
                          bg={
                            confirmacionColors[asignacionActual.estado_confirmacion ?? ""] ??
                            "gray.100"
                          }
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
                          {t("planningOrdersId.assignmentPanel.tags.status")}:{" "}
                          {capitalize(asignacionActual.estado_confirmacion ?? "")}
                        </Box>
                      )}
                      {"estado_validacion" in asignacionActual && (
                        <Tag.Root>
                          <Tag.Label>
                            {t("planningOrdersId.assignmentPanel.tags.validation")}:{" "}
                            {asignacionActual.estado_validacion}
                          </Tag.Label>
                        </Tag.Root>
                      )}
                    </HStack>

                    <HStack gap={2} wrap="wrap" justify="flex-end">
                      <Button variant="subtle" onClick={() => setEditAsignacionOpen(true)} gap={2}>
                        <FiEdit2 />
                        {t("planningOrdersId.assignmentPanel.actions.editCurrent")}
                      </Button>
                      <Button
                        variant="subtle"
                        colorPalette="red"
                        onClick={() => eliminarAsignacion.mutate(String(asignacionActual.id))}
                        gap={2}
                      >
                        <FiTrash2 />
                        {t("planningOrdersId.assignmentPanel.actions.deleteCurrent")}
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
                              ignoreAsignacionId: "",
                            },
                          })
                        }
                        gap={2}
                      >
                        <FiPlus />
                        {t("planningOrdersId.assignmentPanel.actions.createAnother")}
                      </Button>
                    </HStack>
                  </Flex>
                )}

                {/* Historial */}
                <Box w="full" pt={2}>
                  <Table.Root>
                    <Table.Header>
                      <Table.Row>
                        <Table.ColumnHeader>
                          {t("planningOrdersId.assignmentPanel.history.date")}
                        </Table.ColumnHeader>
                        <Table.ColumnHeader>
                          {t("planningOrdersId.assignmentPanel.history.time")}
                        </Table.ColumnHeader>
                        <Table.ColumnHeader>
                          {t("planningOrdersId.assignmentPanel.history.zone")}
                        </Table.ColumnHeader>
                        <Table.ColumnHeader>
                          {t("planningOrdersId.assignmentPanel.history.status")}
                        </Table.ColumnHeader>
                        <Table.ColumnHeader>
                          {t("planningOrdersId.assignmentPanel.history.actions")}
                        </Table.ColumnHeader>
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
                                gap={2}
                              >
                                <FiEdit2 />
                                {t("planningOrdersId.assignmentPanel.history.edit")}
                              </Button>
                              <Button
                                size="xs"
                                variant="subtle"
                                colorPalette="red"
                                onClick={() => eliminarAsignacion.mutate(String(a.id))}
                                gap={2}
                              >
                                <FiTrash2 />
                                {t("planningOrdersId.assignmentPanel.history.delete")}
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
            title={t("planningOrdersId.servicesPanel.title")}
            right={
              <Button size="sm" onClick={openAdd} gap={2}>
                <FiPlus />
                {t("planningOrdersId.servicesPanel.addService")}
              </Button>
            }
          >
            <Table.Root>
              <Table.Header>
                <Table.Row>
                  <Table.ColumnHeader>
                    {t("planningOrdersId.servicesPanel.table.service")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader>
                    {t("planningOrdersId.servicesPanel.table.details")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right">
                    {t("planningOrdersId.servicesPanel.table.quantity")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right">
                    {t("planningOrdersId.servicesPanel.table.unitPrice")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right">
                    {t("planningOrdersId.servicesPanel.table.total")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right">
                    {t("planningOrdersId.servicesPanel.table.actions")}
                  </Table.ColumnHeader>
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
                              const repMsg = opcionRepTextRobusto(opt, t)
                              return (
                                <VStack align="start" gap={0}>
                                  <Text fontSize="xs" color="gray.600">
                                    {t("planningOrdersId.servicesPanel.optionLabelPrefix")}{" "}
                                    {opt.descripcion ?? opt.nombre ?? String(opt.id).slice(0, 6)}
                                  </Text>
                                  {repMsg && (
                                    <Text fontSize="xs" color="fg.muted">
                                      {repMsg}
                                    </Text>
                                  )}
                                </VStack>
                              )
                            }
                            const oid = opcionIdFromDetalle(d)
                            if (oid) {
                              return (
                                <Text fontSize="xs" color="gray.600">
                                  {t("planningOrdersId.servicesPanel.optionLabelPrefix")}{" "}
                                  {oid.slice(0, 6)}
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
                          <Button size="xs" variant="subtle" onClick={() => openEdit(d)} gap={2}>
                            <FiEdit2 />
                            {t("planningOrdersId.servicesPanel.table.edit")}
                          </Button>
                          <Button
                            size="xs"
                            variant="subtle"
                            colorPalette="red"
                            onClick={() => removeLinea.mutate(String(d.id))}
                            gap={2}
                          >
                            <FiTrash2 />
                            {t("planningOrdersId.servicesPanel.table.delete")}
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
              <Dialog.Title>{t("planningOrdersId.dialogs.addService.title")}</Dialog.Title>
            </Dialog.Header>
            <Dialog.Body>
              <VStack align="stretch" gap={3}>
                <CSelect value={nuevoServicioId} onChange={(e) => setNuevoServicioId(e.target.value)}>
                  <option value="">{t("planningOrdersId.dialogs.addService.servicePlaceholder")}</option>
                  {(serviciosActivos ?? []).map((s: any) => (
                    <option key={s.id} value={s.id}>
                      {s.nombre}
                    </option>
                  ))}
                  {serviciosActivos.length === 0 && (
                    <option value="" disabled>
                      {t("planningOrdersId.dialogs.addService.noActiveServices")}
                    </option>
                  )}
                </CSelect>

                {opciones.length > 0 && (
                  <>
                    <CSelect value={opcionId} onChange={(e) => setOpcionId(e.target.value)}>
                      <option value="">{t("planningOrdersId.dialogs.addService.optionPlaceholder")}</option>
                      {opciones.map((o: any) => (
                        <option key={o.id} value={o.id}>
                          {o.descripcion ?? o.nombre ?? o.id}
                          {o?.activo === false
                            ? " " + t("planningOrdersId.dialogs.addService.optionInactiveSuffix")
                            : ""}
                        </option>
                      ))}
                    </CSelect>

                    {(() => {
                      const sel = (opciones ?? []).find((o: any) => String(o.id) === opcionId)
                      const msg = sel ? opcionRepText(sel, t) : ""
                      return msg ? (
                        <Text fontSize="xs" color="fg.muted">
                          {msg}
                        </Text>
                      ) : null
                    })()}
                  </>
                )}

                <Input
                  placeholder={t("planningOrdersId.dialogs.addService.detailsPlaceholder")}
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
                    aria-label={t("planningOrdersId.dialogs.addService.quantityAriaLabel")}
                  />
                  <Input
                    type="number"
                    min={0}
                    step="0.01"
                    value={Number.isFinite(precioUnitario) ? precioUnitario : 0}
                    onChange={(e) => setPrecioUnitario(parseFloat(e.target.value))}
                    maxW="180px"
                    aria-label={t("planningOrdersId.dialogs.addService.unitPriceAriaLabel")}
                    placeholder={t("planningOrdersId.dialogs.addService.unitPricePlaceholder")}
                  />
                  <Text flex="1" textAlign="right">
                    <b>{t("planningOrdersId.dialogs.addService.totalLabel")}</b> {money(totalLinea)}
                  </Text>
                </HStack>
              </VStack>
            </Dialog.Body>
            <Dialog.Footer>
              <HStack justify="end" w="full" gap={2}>
                <Button variant="subtle" onClick={closeAdd} gap={2}>
                  <FiX />
                  {t("planningOrdersId.dialogs.addService.cancel")}
                </Button>
                <Button
                  onClick={() => addLinea.mutate()}
                  disabled={!nuevoServicioId || (opciones.length > 0 && !opcionId)}
                  gap={2}
                >
                  <FiPlus />
                  {t("planningOrdersId.dialogs.addService.add")}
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
                <Dialog.Title>{t("planningOrdersId.dialogs.editService.title")}</Dialog.Title>
              </Dialog.Header>
              <Dialog.Body>
                <VStack align="stretch" gap={3}>
                  <Text fontSize="sm" color="gray.600">
                    {servicioInfo(String(editLinea.servicio_id))?.nombre}
                  </Text>

                  {editOpciones.length > 0 && (
                    <>
                      <CSelect value={editOpcionId} onChange={(e) => setEditOpcionId(e.target.value)}>
                        <option value="">{t("planningOrdersId.dialogs.editService.optionPlaceholder")}</option>
                        {editOpciones.map((o: any) => (
                          <option key={String(o.id)} value={String(o.id)}>
                            {o.descripcion ?? o.nombre ?? o.id}
                            {o?.activo === false
                              ? " " + t("planningOrdersId.dialogs.addService.optionInactiveSuffix")
                              : ""}
                          </option>
                        ))}
                      </CSelect>

                      {(() => {
                        const sel = (editOpciones ?? []).find((o: any) => String(o.id) === editOpcionId)
                        const rep = Number(sel?.repetir_cada ?? 0) || 0
                        return rep > 0 ? (
                          <Text fontSize="xs" color="fg.muted">
                            {t("planningOrdersId.dialogs.editService.recurrenceText", { days: rep })}
                          </Text>
                        ) : null
                      })()}
                    </>
                  )}

                  <Input
                    value={editLinea.descripcion ?? ""}
                    onChange={(e) => setEditLinea((p: any) => ({ ...p, descripcion: e.target.value }))}
                    placeholder={t("planningOrdersId.dialogs.editService.detailsPlaceholder")}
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
                        setEditLinea((p: any) => ({
                          ...p,
                          precio_unitario: parseFloat(e.target.value),
                        }))
                      }
                      maxW="180px"
                      placeholder={t("planningOrdersId.dialogs.editService.unitPricePlaceholder")}
                    />
                    <Text flex="1" textAlign="right">
                      <b>{t("planningOrdersId.dialogs.editService.totalLabel")}</b>{" "}
                      {money(calcTotal(Number(editLinea.cantidad ?? 1), Number(editLinea.precio_unitario ?? 0)))}
                    </Text>
                  </HStack>
                </VStack>
              </Dialog.Body>
              <Dialog.Footer>
                <HStack justify="end" w="full" gap={2}>
                  <Button variant="subtle" onClick={closeEdit} gap={2}>
                    <FiX />
                    {t("planningOrdersId.dialogs.editService.cancel")}
                  </Button>
                  <Button
                    onClick={() =>
                      updateLinea.mutate({
                        descripcion: editLinea.descripcion ?? "",
                        cantidad: Number(editLinea.cantidad ?? 1),
                        precio_unitario: Number(editLinea.precio_unitario ?? 0),
                        total: calcTotal(Number(editLinea.cantidad ?? 1), Number(editLinea.precio_unitario ?? 0)),
                        ...(editOpciones.length > 0 ? { opcion_servicio_id: editOpcionId } : {}),
                      })
                    }
                    gap={2}
                  >
                    <FiSave />
                    {t("planningOrdersId.dialogs.editService.save")}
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
              <Dialog.Title>{t("planningOrdersId.dialogs.assignResponsible.title")}</Dialog.Title>
            </Dialog.Header>
            <Dialog.Body>
              {recursosPersona.length === 0 ? (
                <Text fontSize="sm" color="fg.muted">
                  {t("planningOrdersId.dialogs.assignResponsible.empty")}
                </Text>
              ) : (
                <VStack align="stretch" gap={3}>
                  <Text fontSize="sm" color="fg.muted">
                    {t("planningOrdersId.dialogs.assignResponsible.intro")}
                  </Text>
                  <CSelect
                    value={selectedResponsableId}
                    onChange={(e) => setSelectedResponsableId(e.target.value)}
                  >
                    <option value="">{t("planningOrdersId.dialogs.assignResponsible.placeholder")}</option>
                    {recursosPersona.map((r: any) => (
                      <option key={String(r.id)} value={String(r.id)}>
                        {r.nombre}
                        {r.telefono ? ` · ${r.telefono}` : ""}
                      </option>
                    ))}
                  </CSelect>

                  {(() => {
                    const sel = recursosPersona.find((r: any) => String(r.id) === selectedResponsableId)
                    if (!sel) return null
                    return (
                      <Box fontSize="sm" color="fg.muted">
                        <Text>
                          {t("planningOrdersId.dialogs.assignResponsible.whatsAppPhoneLabel")}{" "}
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
                <Button variant="subtle" onClick={() => setAssignRespOpen(false)} gap={2}>
                  <FiX />
                  {t("planningOrdersId.dialogs.assignResponsible.cancel")}
                </Button>
                <Button
                  onClick={() => asignarResponsable.mutate(selectedResponsableId)}
                  disabled={!selectedResponsableId || asignarResponsable.isPending || recursosPersona.length === 0}
                  gap={2}
                >
                  <FiUserPlus />
                  {t("planningOrdersId.dialogs.assignResponsible.saveAndSend")}
                </Button>
              </HStack>
            </Dialog.Footer>
            <Dialog.CloseTrigger />
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>

      {/* Modal: editar asignación actual */}
      <AssignmentModal
        isOpen={editAsignacionOpen}
        onClose={() => setEditAsignacionOpen(false)}
        asignacionId={asignacionActual ? String(asignacionActual.id) : undefined}
        initialDate={asignacionActual?.fecha}
        initialTime={String(asignacionActual?.hora_inicio ?? "").slice(0, 5)}
        initialZonaId={asignacionActual?.zona_id ? String(asignacionActual.zona_id) : undefined}
        initialTipoServicioId={
          asignacionActual?.tipo_servicio_id ? String(asignacionActual.tipo_servicio_id) : undefined
        }
        orderId={orden?.id ? String(orden.id) : undefined}
        onSuccess={() => {
          qc.invalidateQueries({ queryKey: ["asignaciones-orden", id] })
          qc.invalidateQueries({ queryKey: ["orden", id] })
          setEditAsignacionOpen(false)
        }}
      />

      {/* Modal: enviar QR al operador */}
      <Dialog.Root open={sendQrOpen} onOpenChange={(d: any) => setSendQrOpen(!!d.open)}>
        <Dialog.Backdrop />
        <Dialog.Positioner>
          <Dialog.Content>
            <Dialog.Header>
              <Dialog.Title>{t("planningOrdersId.dialogs.sendOperatorQr.title")}</Dialog.Title>
            </Dialog.Header>
            <Dialog.Body>
              <VStack align="stretch" gap={3}>
                <Text fontSize="sm" color="fg.muted">
                  {t("planningOrdersId.dialogs.sendOperatorQr.intro")}
                </Text>
                <Input
                  placeholder={t("planningOrdersId.dialogs.sendOperatorQr.phonePlaceholder")}
                  value={operadorTelefono}
                  onChange={(e) => setOperadorTelefono(e.target.value)}
                />
              </VStack>
            </Dialog.Body>
            <Dialog.Footer>
              <HStack justify="end" w="full" gap={2}>
                <Button variant="subtle" onClick={() => setSendQrOpen(false)} gap={2}>
                  <FiX />
                  {t("planningOrdersId.dialogs.sendOperatorQr.cancel")}
                </Button>
                <Button
                  onClick={() => enviarQrOperador.mutate(operadorTelefono)}
                  disabled={!operadorTelefono || enviarQrOperador.isPending}
                  gap={2}
                >
                  <FiSend />
                  {t("planningOrdersId.dialogs.sendOperatorQr.send")}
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
                  {forceMode === "confirmar"
                    ? t("planningOrdersId.dialogs.conflict.confirmTitle")
                    : t("planningOrdersId.dialogs.conflict.finishTitle")}
                </Dialog.Title>
              </Dialog.Header>
              <Dialog.Body>
                <VStack align="stretch" gap={2}>
                  <Text>{t("planningOrdersId.dialogs.conflict.intro")}</Text>
                  <Box borderWidth="1px" borderRadius="md" p={3} bg="gray.50">
                    <Text fontSize="sm" whiteSpace="pre-wrap">
                      {conflictDescription(forceAsignacion, t)}
                    </Text>
                  </Box>
                  <Text fontSize="sm" color="fg.muted">
                    {t("planningOrdersId.dialogs.conflict.hint")}
                  </Text>
                </VStack>
              </Dialog.Body>
              <Dialog.Footer>
                <HStack justify="end" w="full" gap={2}>
                  <Button variant="subtle" onClick={() => setForceDialogOpen(false)} gap={2}>
                    <FiX />
                    {t("planningOrdersId.dialogs.conflict.cancel")}
                  </Button>
                  <Button
                    onClick={() => {
                      const a = forceAsignacion
                      setForceDialogOpen(false)
                      if (!a?.id) return
                      if (forceMode === "confirmar") {
                        confirmarPrimeraAsignacion.mutate({ a, force: true }, { onSuccess: () => cambiarEstado.mutate("confirmada") })
                      } else {
                        resolverAsignacionActual.mutate({ a, force: true }, { onSuccess: () => cambiarEstado.mutate("finalizada") })
                      }
                    }}
                    loading={
                      cambiarEstado.isPending ||
                      confirmarPrimeraAsignacion.isPending ||
                      resolverAsignacionActual.isPending
                    }
                    gap={2}
                  >
                    <FiCheck />
                    {forceMode === "confirmar"
                      ? t("planningOrdersId.dialogs.conflict.confirmAnyway")
                      : t("planningOrdersId.dialogs.conflict.finishAnyway")}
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
