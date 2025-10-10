// =============================
// src/routes/$dominio/planning/orders/new.tsx
// Wizard: Usuario → Cliente → Dirección → Servicios → Agenda (+ modal asignación)
// =============================

import { createRoute, useNavigate } from "@tanstack/react-router"
import { DominioLayoutRoute } from "../../_layout"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  chakra, Box, Button, Container, Heading, HStack, VStack, Input, Spinner, Text,
  Tabs, Table, Alert, Flex, Dialog
} from "@chakra-ui/react"
import {
  UsersService,
  DireccionClienteService,
  ServiciosService,
  OpcionesServicioService,
  OrdenServicioService,
  type OrdenServicioCreate,
  ZonasGeograficasService,
  OpenAPI
} from "@/client"
import { ClienteModal } from "@/components/Clientes/ClientesModal"
import { Field } from "@/components/ui/field"
import { useEffect, useMemo, useState } from "react"
import useCustomToast from "@/hooks/useCustomToast"
import { useDominio } from "@/hooks/useDominio"

const CSelect = chakra("select")
type UUID = string

// ---- extras festivos ----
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
const esFestivoFecha = (lista: Festivo[] | undefined, ymd: string) => {
  if (!lista?.length) return false
  const [, M, D] = ymd.split("-").map(Number)
  return lista.some(f => {
    if (f.activo === false) return false
    if (f.recurrente) return Number(f.dia) === D && Number(f.mes) === M
    return f.fecha === ymd
  })
}

// === helpers dinero/total ===
const money = (n?: number) =>
  typeof n === "number" && isFinite(n)
    ? n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : "0.00"

const calcTotal = (cantidad: number, unit: number) =>
  Number.isFinite(cantidad) && Number.isFinite(unit) ? +(cantidad * unit).toFixed(2) : 0

// --- repetición: helpers de formateo ---
const formatDMY = (ymd?: string | null) => {
  if (!ymd) return ""
  const s = String(ymd).slice(0, 10)
  const [y, m, d] = s.split("-")
  return y && m && d ? `${d}/${m}/${y}` : String(ymd)
}

/** Devuelve el texto "Repite: cada X día(s) · se expandirá hasta el DD/MM/YYYY" si aplica */
const servicioRepText = (s: any) => {
  if (!s) return ""
  const rep =
    Number(s?.repite_cada ?? s?.repetir_cada ?? s?.cada_dias ?? 0) || 0
  if (rep <= 0) return ""
  const fin = s?.fecha_fin ?? s?.fecha_fin_servicio ?? null
  const base = `Repite: cada ${rep} día(s)`
  return fin ? `${base} · se expandirá hasta el ${formatDMY(fin)}` : base
}

const opcionRepText = (o?: any) => {
  if (!o) return ""
  const rep = Number(o?.repetir_cada ?? 0) || 0
  return rep > 0 ? `Repite: cada ${rep} día(s)` : ""
}

/** Normaliza cualquier representación de duración a minutos.
 * Acepta:
 *  - número minutos (90)
 *  - string "H:MM" o "HH:MM"
 *  - "HHmm" (por ej. "1015" -> 10*60+15). Para números, también si n<2400 y n%100<60.
 */
const toMinutes = (v: any): number => {
  if (v == null) return 0
  if (typeof v === "number" && isFinite(v)) {
    const n = Math.round(v)
    if (n >= 100 && n < 2400 && n % 100 < 60) {
      const hh = Math.floor(n / 100)
      const mm = n % 100
      return hh * 60 + mm
    }
    return Math.max(0, n)
  }
  const s = String(v).trim()
  if (!s) return 0
  if (/^\d{1,2}:\d{2}$/.test(s)) {
    const [h, m] = s.split(":").map(n => parseInt(n, 10))
    return (h || 0) * 60 + (m || 0)
  }
  if (/^\d{3,4}$/.test(s)) {
    const hh = s.length === 3 ? parseInt(s.slice(0, 1), 10) : parseInt(s.slice(0, 2), 10)
    const mm = parseInt(s.slice(-2), 10)
    if (mm < 60) return (hh || 0) * 60 + (mm || 0)
  }
  const n = parseFloat(s)
  return isFinite(n) ? Math.max(0, Math.round(n)) : 0
}

type Linea = {
  servicio_id: string
  opcion_servicio_id?: string | null
  opcion_meta?: {
    id: string
    descripcion?: string | null
    repetir_cada?: number | null
    duracion_minutos?: number | null
  }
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

// para servicios activos (bool, 0/1,"0"/"1","true")
const isActive = (v: any) => v === true || v === 1 || v === "1" || v === "true";

export const DominioPlanningOrdersNewRoute = createRoute({
  path: "/planning/orders/new",
  getParentRoute: () => DominioLayoutRoute,
  component: OrderWizardPage,
  // ✅ aceptar preloads desde Disponibilidad
  validateSearch: (search: Record<string, unknown>) => ({
    zonaId: (search.zonaId as string) ?? "",
    servicioId: (search.servicioId as string) ?? "",
    opcionId: (search.opcionId as string) ?? "",
    fecha: (search.fecha as string) ?? "",
    hora: (search.hora as string) ?? "",
  }),
})

function OrderWizardPage() {
  const dominio = useDominio()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const preload = DominioPlanningOrdersNewRoute.useSearch() as {
    zonaId?: string; servicioId?: string; opcionId?: string; fecha?: string; hora?: string
  }
  const preloadHora = (preload.hora || "").slice(0, 5)
  const cameFromDisponibilidad = !!preloadHora // para forzar en 409 si procede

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

  // SOLO activos para el picker
  const serviciosActivos = useMemo(
    () => (servicios as any[]).filter(s => isActive((s as any)?.activo)),
    [servicios]
  )

  const [lineas, setLineas] = useState<Linea[]>([])
  const addLinea = (l: Linea) => setLineas((prev) => [...prev, l])
  const removeLinea = (idx: number) => setLineas((prev) => prev.filter((_, i) => i !== idx))

  const [showPreloadedHint, setShowPreloadedHint] = useState(false)

  const [preloadedServicioId, setPreloadedServicioId] = useState<string>("")
  const [preloadedOpcionId, setPreloadedOpcionId] = useState<string>("")

  // === Modal editar línea ===
  const [editIdx, setEditIdx] = useState<number | null>(null)
  const [editDraft, setEditDraft] = useState<Linea | null>(null)
  const openEdit = (idx: number) => {
    const l = lineas[idx]
    setEditIdx(idx)
    setEditDraft({ ...l })
  }
  const closeEdit = () => {
    setEditIdx(null)
    setEditDraft(null)
  }
  const saveEdit = () => {
    if (editIdx === null || !editDraft) return
    const cantidad = Number(editDraft.cantidad || 0)
    const unit = Number(editDraft.precio_unitario || 0)
    const total = calcTotal(cantidad, unit)
    setLineas(prev => prev.map((l, i) => i === editIdx ? { ...l, descripcion: editDraft.descripcion ?? "", cantidad, precio_unitario: unit, total } : l))
    closeEdit()
  }

  // -------------------
  // PASO 5: Preselección de Agenda
  // -------------------
  const { data: zonas, isLoading: loadingZonas } = useQuery({
    queryKey: ["zonas"],
    queryFn: () => ZonasGeograficasService.zonasGeograficasListarZonas(),
    staleTime: 5 * 60_000,
  })

  const [zonaId, setZonaId] = useState<string>("")
  const [fecha, setFecha] = useState<string>(new Date().toISOString().slice(0, 10))
  const [hora, setHora] = useState<string>("")

  // aplicar preloads (zona/fecha/hora) al montar
  useEffect(() => {
    if (preload.zonaId) setZonaId(preload.zonaId)
    if (preload.fecha) setFecha(preload.fecha)
    if (preloadHora) setHora(preloadHora)
  }, [preload.zonaId, preload.fecha, preloadHora])

  const selectedZona = useMemo(
    () => (zonas ?? []).find((z: any) => String(z.id) === zonaId) ?? null,
    [zonas, zonaId]
  )

  const base = (OpenAPI as any)?.BASE || ""
  const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"

  const { data: festivosZona = [] } = useQuery({
    queryKey: ["festivos-zona", zonaId],
    enabled: !!zonaId,
    queryFn: async () => {
      const url = `${String(base).replace(/\/$/, "")}/festivos/?zona_id=${zonaId}`
      const resp = await fetch(url, { credentials: cred as RequestCredentials })
      if (!resp.ok) throw new Error(await resp.text())
      return (await resp.json()) as Festivo[]
    },
    staleTime: 5 * 60_000,
  })

  const [diaCerradoMsg, setDiaCerradoMsg] = useState<string | null>(null)

  // servicio base editable (por defecto, el de mayor duración entre las líneas)
  const [servicioBaseId, setServicioBaseId] = useState<string>("")

  // si vienen datos precargados de servicio, preseleccionarlo en el picker (NO añadir línea)
  useEffect(() => {
    if (preload.servicioId && lineas.length === 0) {
      const existsAndActive = (servicios as any[]).some(
        s => String(s.id) === preload.servicioId && isActive((s as any)?.activo)
      )
      if (existsAndActive) {
        setPreloadedServicioId(preload.servicioId)
        setShowPreloadedHint(true)
      }
    }
    if (preload.opcionId) {
      setPreloadedOpcionId(preload.opcionId)
    }
  }, [preload.servicioId, preload.opcionId, servicios, lineas.length])

  useEffect(() => {
    if (lineas.length === 0) {
      setServicioBaseId("")
      // no tocar hora si viene precargada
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

  // booleando el festivo para no depender del array completo en el efecto
  const festivoSeleccionado = useMemo(
    () => esFestivoFecha(festivosZona as Festivo[], fecha),
    [festivosZona, fecha])

  const servicioBaseOptions = useMemo(() => {
    const items = lineas.map(l => {
      const s = (servicios as any[]).find(x => String(x.id) === l.servicio_id)
      return { id: l.servicio_id, descripcion: s?.nombre ?? l.servicio_id }
    })
    const map = new Map(items.map(i => [i.id, i]))
    return [{ id: "", descripcion: "Selecciona servicio base" }, ...Array.from(map.values())]
  }, [lineas, servicios])

  const servicioBaseSeleccionado = useMemo(
    () => (servicios as any[]).find(x => String(x.id) === servicioBaseId) ?? null,
    [servicios, servicioBaseId]
  )

  // Horas disponibles (zona + servicio base + fecha)
  const [loadingHoras, setLoadingHoras] = useState(false)
  const [horaOptions, setHoraOptions] = useState<{ id: string; descripcion: string }[]>([
    { id: "", descripcion: "Selecciona una hora" },
  ])

  useEffect(() => {
    if (!zonaId || !servicioBaseId || !fecha) {
      setDiaCerradoMsg(null)
      setHoraOptions([{ id: "", descripcion: "Selecciona una hora" }])
      // 🔧 cambio mínimo: no limpiamos la hora si venía precargada
      if (!preloadHora && hora !== "") setHora("")
      return
    }
    let cancel = false; (async () => {
      setLoadingHoras(true)
      try {
        const z: any = selectedZona
        let msg: string | null = null
        if (z) {
          const d = new Date(`${fecha}T00:00:00`)
          const dow = d.getDay()
          if (dow === 6 && !z.sabado_habil) msg = "Sábado no habilitado en esta zona"
          else if (dow === 0 && !z.domingo_habil) msg = "Domingo no habilitado en esta zona"
          else if (festivoSeleccionado && !z.festivo_habil)
            msg = "Festivo no habilitado en esta zona"
        }

        if (msg) {
          if (!cancel) {
            setDiaCerradoMsg(msg)
            setHoraOptions([{ id: "", descripcion: "Selecciona una hora" }])
            if (!preloadHora && hora !== "") setHora("")
            setLoadingHoras(false)
          }
          return
        }
        setDiaCerradoMsg(null)

        const endpoint = `${base.replace(/\/$/, "")}/disponibilidad/`
        const params = new URLSearchParams()
        params.set("zona_id", zonaId)
        params.set("fecha", fecha)
        params.set("tipo_servicio_id", servicioBaseId)

        // (opcional) si la línea base tiene opción, enviarla para más precisión
        const lineaBase = lineas.find(l => l.servicio_id === servicioBaseId)
        if (lineaBase?.opcion_servicio_id) {
          params.set("opcion_servicio_id", String(lineaBase.opcion_servicio_id))
        }

        // 👉 cantidad de la línea base
        const cantidadBase = Math.max(1, Number(lineaBase?.cantidad ?? 1))
        params.set("cantidad", String(cantidadBase))

        // (opcional) preferencia por la hora precargada/seleccionada
        const prefer = (hora || preloadHora || "").slice(0, 5)
        if (prefer) params.set("prefer_hora", prefer)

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
  }, [zonaId, servicioBaseId, fecha, festivoSeleccionado, preloadHora, lineas, selectedZona, base, hora])

  // 🔧 si hay hora precargada y ya tenemos opciones, seleccionarla
  useEffect(() => {
    if (!preloadHora) return
    if (hora) return
    if (horaOptions.some(o => o.id === preloadHora)) {
      setHora(preloadHora)
    }
  }, [horaOptions, preloadHora, hora])

  // -------------------
  // Helpers: duración segura
  // -------------------
  const getDuracionMinutos = (l: Linea, catalogoServicios: any[]): number => {
    const fromOpcion = toMinutes(l.opcion_meta?.duracion_minutos ?? 0)
    if (fromOpcion > 0) return fromOpcion
    const s = (catalogoServicios || []).find(x => String(x.id) === l.servicio_id)
    return toMinutes(
      s?.duracion_total ??
      s?.duracion ??
      s?.duracion_minutos ??
      s?.minutos ??
      s?.tiempo_estimado ??
      s?.tiempo ?? 0
    )
  }

  // -------------------
  // Crear orden (con reintento forzado si vienes de Disponibilidad y hay 409)
  // -------------------
  const crearOrden = useMutation({
    mutationFn: async () => {
      const horaISO = hora && hora.length === 5 ? `${hora}:00` : (hora || "08:00:00")
      const payload: OrdenServicioCreate = {
        cliente_id: clienteId as UUID,
        direccion_id: direccionId as UUID,
        observaciones: null,
        fecha,
        hora_inicio: horaISO as any,
        zona_id: zonaId as UUID,
        detalles: lineas.map((l) => {
          const det: any = {
            servicio_id: l.servicio_id as UUID,
            opcion_servicio_id: l.opcion_servicio_id ?? null,
            cantidad: l.cantidad,
            descripcion: l.descripcion ?? null,
            precio_unitario: l.precio_unitario ?? 0,
            total: +((l.cantidad || 0) * (l.precio_unitario || 0)).toFixed(2),
          }
          const dmin = getDuracionMinutos(l, servicios as any[])
          if (dmin > 0) det.duracion_minutos = dmin
          return det
        }) as any,
      }

      try {
        // primer intento normal
        return await OrdenServicioService.ordenServicioCrearOrdenServicio(payload, false)
      } catch (e: any) {
        // si venimos de Disponibilidad y el slot es el mismo, reintentar forzando
        const sameSlot = cameFromDisponibilidad && hora.slice(0, 5) === preloadHora
        if (e?.status === 409 && sameSlot) {
          return await OrdenServicioService.ordenServicioCrearOrdenServicio(payload, true)
        }
        throw e
      }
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

      if (e?.status === 409) {
        showErrorToast("Conflicto de asignación. Cambia zona/fecha/hora.")
      } else {
        showErrorToast(serverDetail)
      }
      console.error("Error creando orden:", e)
    },
  })

  // Abre el modal de progreso mientras se crea la orden
  const isCreatingOrder = crearOrden.isPending

  const canCreate =
    !!userId &&
    !!clienteId &&
    !!direccionId &&
    lineas.length > 0 &&
    !!zonaId &&
    !!fecha &&
    !!hora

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
            {showPreloadedHint && (
              <Alert.Root status="info" mb={3}>
                <Alert.Indicator />
                <VStack align="start" gap={1}>
                  <Alert.Title>Servicio {preloadedOpcionId ? "y opción" : ""} precargado{preloadedOpcionId ? "s" : ""}</Alert.Title>
                  <Alert.Description>
                    {preloadedOpcionId
                      ? "Revisa Detalles, Cantidad y Unitario y pulsa Añadir."
                      : "El servicio viene precargado. Si este servicio tiene opciones/tramos, selecciona uno antes de Añadir."}
                  </Alert.Description>
                  <Button
                    size="xs"
                    variant="subtle"
                    onClick={() => setShowPreloadedHint(false)}
                  >
                    Entendido
                  </Button>
                </VStack>
              </Alert.Root>
            )}
            <LineaPicker
              servicios={serviciosActivos as any[]}
              onAdd={addLinea}
              initialServicioId={preloadedServicioId}
              initialOpcionId={preloadedOpcionId}
            />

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

                          {l.opcion_servicio_id && (
                            <Text fontSize="xs" color="gray.600">
                              Opción: {l.opcion_meta?.descripcion ?? String(l.opcion_servicio_id).slice(0, 6)}
                            </Text>
                          )}
                          {(l.opcion_meta?.repetir_cada ?? 0) > 0 ? (
                            <Text fontSize="xs" color="fg.muted" mt={1}>
                              Repite: cada {l.opcion_meta!.repetir_cada} día(s)
                            </Text>
                          ) : (servicioRepText(s) && (
                            <Text fontSize="xs" color="fg.muted" mt={1}>
                              {servicioRepText(s)}
                            </Text>
                          )
                          )}
                        </VStack>
                      </Table.Cell>

                      <Table.Cell>{l.descripcion ?? "—"}</Table.Cell>
                      <Table.Cell textAlign="right">{l.cantidad}</Table.Cell>
                      <Table.Cell textAlign="right">{money(l.precio_unitario)}</Table.Cell>
                      <Table.Cell textAlign="right">{money(l.total)}</Table.Cell>

                      <Table.Cell textAlign="right">
                        <HStack justify="end" gap={2}>
                          <Button
                            size="xs"
                            variant="subtle"
                            onClick={() => openEdit(idx)}
                          >
                            Editar
                          </Button>
                          <Button
                            size="xs"
                            variant="subtle"
                            colorPalette="red"
                            onClick={() => removeLinea(idx)}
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
          </Box>
        </Tabs.Content>

        {/* Paso 5: Agenda */}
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

                {/* ⬇️ NUEVO: mostrar opción seleccionada (si la hay) + duración */}
                {(() => {
                  const lineaBase = lineas.find(l => l.servicio_id === servicioBaseId)
                  return (
                    <>
                      {lineaBase?.opcion_servicio_id && (
                        <Text fontSize="xs" color="fg.muted" mt={1}>
                          Opción seleccionada: {lineaBase.opcion_meta?.descripcion ?? String(lineaBase.opcion_servicio_id).slice(0, 6)}
                          {typeof lineaBase.opcion_meta?.duracion_minutos === "number" && lineaBase.opcion_meta.duracion_minutos > 0
                            ? ` · Duración: ${lineaBase.opcion_meta.duracion_minutos} min`
                            : ""}
                          {typeof lineaBase.cantidad === "number" && lineaBase.cantidad > 1
                            ? ` · Cant.: ${lineaBase.cantidad}`
                            : ""}
                        </Text>
                      )}

                      {(lineaBase?.opcion_meta?.repetir_cada ?? 0) > 0 ? (
                        <Text fontSize="xs" color="fg.muted" mt={1}>
                          Repite (opción): cada {lineaBase!.opcion_meta!.repetir_cada} día(s)
                        </Text>
                      ) : (servicioBaseSeleccionado && servicioRepText(servicioBaseSeleccionado) ? (
                        <Text fontSize="xs" color="fg.muted" mt={1}>
                          {servicioRepText(servicioBaseSeleccionado)}
                        </Text>
                      ) : null)}
                    </>
                  )
                })()}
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
                      disabled={!!diaCerradoMsg}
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

              {diaCerradoMsg && (
                <Alert.Root status="warning" mt={2}>
                  <Alert.Indicator />
                  <Alert.Title>Día no habilitado</Alert.Title>
                  <Alert.Description>
                    {diaCerradoMsg}. Cambia la fecha o selecciona otra zona.
                  </Alert.Description>
                </Alert.Root>
              )}

            </VStack>
          </Box>
        </Tabs.Content>
      </Tabs.Root>

      <HStack mt={4} gap={3} justify="space-between" w="full">
        <Button
          variant="subtle"
          onClick={() => navigate({ to: "/$dominio/planning/orders", params: { dominio: dominio! } })}
          disabled={isCreatingOrder}
        >
          Cancelar
        </Button>

        <Button
          onClick={() => crearOrden.mutate()}
          disabled={!canCreate || isCreatingOrder}
          loading={isCreatingOrder}
        >
          Crear orden
        </Button>

      </HStack>

      {/* Modal de progreso de creación de orden */}
      <Dialog.Root
        open={isCreatingOrder}
        onOpenChange={() => { /* impedir cierre manual mientras procesa */ }}
      >
        <Dialog.Backdrop />
        <Dialog.Positioner>
          <Dialog.Content>
            <Dialog.Header>
              <Dialog.Title>Creando orden…</Dialog.Title>
            </Dialog.Header>
            <Dialog.Body>
              <VStack align="center" gap={3} py={2}>
                <Spinner />
                <Text fontSize="sm" color="fg.muted" textAlign="center">
                  Procesando la creación{servicioBaseSeleccionado && servicioRepText(servicioBaseSeleccionado) ? " y configurando repeticiones…" : "…"}
                </Text>
              </VStack>
            </Dialog.Body>
            {/* Sin CloseTrigger: se cierra solo cuando termina la mutación */}
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>

      {/* Modal editar línea */}
      {editDraft && (
        <Dialog.Root
          open={editIdx !== null}
          onOpenChange={(d: any) => { if (!d.open) closeEdit() }}>
          <Dialog.Backdrop />
          <Dialog.Positioner>
            <Dialog.Content>
              <Dialog.Header>
                <Dialog.Title>Editar servicio</Dialog.Title>
              </Dialog.Header>
              <Dialog.Body>
                <VStack align="stretch" gap={3}>
                  <Input
                    placeholder="Detalles"
                    value={editDraft.descripcion ?? ""}
                    onChange={(e) => setEditDraft(p => p ? { ...p, descripcion: e.target.value } : p)}
                  />
                  <HStack gap={2}>
                    <Input
                      type="number"
                      min={1}
                      step={1}
                      value={editDraft.cantidad}
                      onChange={(e) => setEditDraft(p => p ? { ...p, cantidad: Number(e.target.value) } : p)}
                      maxW="140px"
                      aria-label="Cantidad"
                    />
                    <Input
                      type="number"
                      min={0}
                      step="0.01"
                      value={editDraft.precio_unitario}
                      onChange={(e) => setEditDraft(p => p ? { ...p, precio_unitario: parseFloat(e.target.value) } : p)}
                      maxW="180px"
                      aria-label="Precio unitario"
                      placeholder="Precio unitario"
                    />
                    <Text ml="auto">
                      <b>Total:</b> {money(calcTotal(Number(editDraft.cantidad || 0), Number(editDraft.precio_unitario || 0)))}
                    </Text>
                  </HStack>
                </VStack>
              </Dialog.Body>
              <Dialog.Footer>
                <HStack justify="end" w="full" gap={2}>
                  <Button variant="subtle" onClick={closeEdit}>Cancelar</Button>
                  <Button onClick={saveEdit}>Guardar</Button>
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

function LineaPicker({
  servicios,
  onAdd,
  initialServicioId,
  initialOpcionId,
}: {
  servicios: any[]
  onAdd: (l: Linea) => void
  initialServicioId?: string
  initialOpcionId?: string
}) {
  const [servicioId, setServicioId] = useState<string>("")
  const [opcionId, setOpcionId] = useState<string>("")
  const [opciones, setOpciones] = useState<any[]>([])
  const [cantidad, setCantidad] = useState<number>(1)
  const [descripcion, setDescripcion] = useState<string>("")
  const [precioUnitario, setPrecioUnitario] = useState<number>(0)

  useEffect(() => {
    if (initialServicioId && !servicioId) {
      setServicioId(initialServicioId)
    }
  }, [initialServicioId, servicioId])

  const total = calcTotal(cantidad, precioUnitario)

  const servicioSeleccionado = useMemo(
    () => (servicios ?? []).find((s: any) => String(s.id) === servicioId),
    [servicios, servicioId]
  )

  const opcionSeleccionada = useMemo(
    () => (opciones ?? []).find((o: any) => String(o.id) === opcionId),
    [opciones, opcionId]
  )

  useEffect(() => {
    let cancel = false
    setOpcionId("")
    setOpciones([])
    if (!servicioId) return
    ; (async () => {
      try {
        const data = await OpcionesServicioService
          .opcionesServicioListarOpcionesPorServicio(servicioId)
        const arr = Array.isArray(data) ? data : []

        if (!cancel) {
          setOpciones(arr)
          if (initialOpcionId && arr.some((o: any) => String(o.id) === String(initialOpcionId))) {
            setOpcionId(String(initialOpcionId))    // <-- preselección real
          }
        }
      } catch {
        if (!cancel) setOpciones([])
      }
    })()
    return () => { cancel = true }
  }, [servicioId, initialOpcionId])

  return (
    <Flex w="full" gap={3} align="end" wrap="nowrap">
      {/* IZQUIERDA: Servicio + Opción + Detalles */}
      <HStack gap={2} flex="1" minW={0}>
        <VStack align="stretch" gap={1} w="260px" flexShrink={0}>
          {/* Servicio */}
          <CSelect
            value={servicioId}
            onChange={(e) => setServicioId(e.target.value)}
          >
            <option value="">— Seleccionar servicio —</option>
            {(servicios ?? []).map((s: any) => (
              <option key={s.id} value={s.id}>{s.nombre}</option>
            ))}
          </CSelect>

          {/* Texto informativo del servicio (solo si no hay opción elegida) */}
          {servicioSeleccionado && !opcionId && servicioRepText(servicioSeleccionado) && (
            <Text fontSize="xs" color="fg.muted">
              {servicioRepText(servicioSeleccionado)}
            </Text>
          )}
          {/* selector de opción/tramo si el servicio tiene opciones */}
          {opciones.length > 0 && (
            <>
              <CSelect
                value={opcionId}
                onChange={(e) => setOpcionId(e.target.value)}
              >
                <option value="">— Seleccionar opción/tramo —</option>
                {opciones.map((o: any) => (
                  <option key={o.id} value={o.id}>
                    {o.descripcion ?? o.nombre ?? o.id}
                    {o?.activo === false ? " · (inactiva)" : ""}
                  </option>
                ))}
              </CSelect>
              {opciones.length > 0 && !opcionId && (
                <Text fontSize="xs" color="fg.muted">
                  Selecciona un tramo/opción para poder añadir el servicio.
                </Text>
              )}

              {/* Texto informativo de recurrencia por opción */}
              {opcionSeleccionada && opcionRepText(opcionSeleccionada) && (
                <Text fontSize="xs" color="fg.muted">
                  {opcionRepText(opcionSeleccionada)}
                </Text>
              )}
            </>
          )}
        </VStack>

        <Input
          placeholder="Detalles (m², habitaciones, BTU, etc.)"
          value={descripcion}
          onChange={(e) => setDescripcion(e.target.value)}
          flex="1"
          minW={0}
        />
      </HStack>

      {/* DERECHA: Cantidad + Unitario */}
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

      {/* Total + botón */}
      <Text ml="auto" whiteSpace="nowrap">
        <b>Total:</b> {money(total)}
      </Text>
      <Button
        onClick={() => {
          if (servicioId) {
            if (!servicioId) return
            // Si el servicio TIENE opciones, exigimos elegir una
            if (opciones.length > 0 && !opcionId) return

            // calcular duración de la opción seleccionada (si existe) y guardarla normalizada
            const dmin = toMinutes(
              opcionSeleccionada?.duracion_total ??
              opcionSeleccionada?.duracion_minutos ??
              opcionSeleccionada?.minutos ??
              opcionSeleccionada?.tiempo ?? 0
            )

            onAdd({
              servicio_id: servicioId,
              opcion_servicio_id: opcionId || null, // guarda la opción elegida
              opcion_meta: opcionSeleccionada
                ? {
                  id: opcionSeleccionada.id,
                  descripcion: opcionSeleccionada.descripcion ?? opcionSeleccionada.nombre ?? null,
                  repetir_cada: Number(opcionSeleccionada.repetir_cada ?? 0) || null,
                  duracion_minutos: dmin > 0 ? dmin : null,
                }
                : undefined,
              cantidad,
              descripcion,
              precio_unitario: precioUnitario,
              total,
            })
            // reset
            setServicioId("")
            setOpcionId("")
            setOpciones([])
            setDescripcion("")
            setCantidad(1)
            setPrecioUnitario(0)
          }
        }}
        disabled={!servicioId || (opciones.length > 0 && !opcionId)}
        flexShrink={0}
      >
        Añadir
      </Button>
    </Flex>
  )
}

export default OrderWizardPage
