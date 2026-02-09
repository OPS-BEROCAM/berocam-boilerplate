// =============================
// src/routes/$dominio/planning/orders/new.tsx
// Wizard: Usuario → Cuenta de facturación → Dirección → Servicios → Agenda (+ modal asignación)
// =============================

import { createRoute, useNavigate, redirect } from "@tanstack/react-router"
import { DominioLayoutRoute } from "../../_layout"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  chakra, Box, Button, Container, Heading, HStack, VStack, Input, Spinner, Text,
  Tabs, Table, Alert, Flex, Dialog, Popover, Icon
} from "@chakra-ui/react"
import {
  UsersService,
  DireccionService,
  ServiciosService,
  OpcionesServicioService,
  OrdenServicioService,
  type OrdenServicioCreate,
  MetodoPago,
  ZonasGeograficasService,
  OpenAPI,
  type UserPublic,
} from "@/client"
import { RouteTemplate, isRouteAllowedForRole, mapRawRole, getHomeRouteForRole, } from "@/security/rolePermissions"
import { CuentaModal } from "@/components/Clientes/ClientesModal"
import { Field } from "@/components/ui/field"
import { useEffect, useMemo, useState } from "react"
import useCustomToast from "@/hooks/useCustomToast"
import { useDominio } from "@/hooks/useDominio"
import { FiChevronDown, FiSearch } from "react-icons/fi"
import { useTranslation } from "react-i18next"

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

/** Devuelve el texto de repetición de servicio, usando i18n */
const servicioRepText = (s: any, t: (key: string, opts?: any) => string) => {
  if (!s) return ""
  const rep =
    Number(s?.repite_cada ?? s?.repetir_cada ?? s?.cada_dias ?? 0) || 0
  if (rep <= 0) return ""
  const fin = s?.fecha_fin ?? s?.fecha_fin_servicio ?? null
  if (fin) {
    return t("planningOrdersNew.recurrence.serviceWithEnd", {
      days: rep,
      endDate: formatDMY(fin),
    })
  }
  return t("planningOrdersNew.recurrence.serviceBase", { days: rep })
}

const opcionRepText = (o: any, t: (key: string, opts?: any) => string) => {
  if (!o) return ""
  const rep = Number(o?.repetir_cada ?? 0) || 0
  return rep > 0 ? t("planningOrdersNew.recurrence.option", { days: rep }) : ""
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

// ============================
// Seleccionable con búsqueda (selección única)
// ============================
function SearchableSelect({
  label,
  placeholder,
  options,
  value,
  onChange,
  searchValue,
  onQueryChange,
  minW = "260px",
  disabled = false,
  isLoading = false,
}: {
  label?: string
  placeholder?: string
  options: { id: string; descripcion: React.ReactNode; searchableText?: string }[]
  value: string
  onChange: (id: string) => void
  searchValue?: string
  onQueryChange?: (q: string) => void
  minW?: string | number
  disabled?: boolean
  isLoading?: boolean
}) {
  const { t } = useTranslation("$dominio")
  const [internalQuery, setInternalQuery] = useState(searchValue ?? "")

  useEffect(() => {
    if (searchValue !== undefined) {
      setInternalQuery(searchValue)
    }
  }, [searchValue])

  const query = searchValue ?? internalQuery

  const setQuery = (q: string) => {
    if (searchValue === undefined) {
      setInternalQuery(q)
    }
    onQueryChange?.(q)
  }

  const effectivePlaceholder =
    placeholder ?? t("planningOrdersNew.searchableSelect.placeholder")

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return options
    return options.filter((o) => {
      const txt =
        typeof o.descripcion === "string"
          ? o.descripcion
          : (o.searchableText || "")
      return txt.toLowerCase().includes(q)
    })
  }, [query, options])

  const selectedLabel = useMemo(
    () => options.find((o) => String(o.id) === String(value))?.descripcion ?? "",
    [options, value]
  )

  return (
    <Box minW={minW} whiteSpace="normal" opacity={disabled ? 0.6 : 1}>
      {label ? (
        <Text mb={1} color="gray.600" fontSize="sm">
          {label}
        </Text>
      ) : null}

      <Popover.Root>
        <Popover.Trigger disabled={disabled}>
          <Button
            variant="outline"
            size="sm"
            w="full"
            disabled={disabled}
            loading={isLoading}
          >
            <HStack w="full" justify="space-between">
              <Text
                color={selectedLabel ? "inherit" : "gray.500"}
                css={{
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                  display: "block",
                  maxWidth: "calc(100% - 18px)",
                }}
              >
                {selectedLabel || effectivePlaceholder}
              </Text>
              <Icon as={FiChevronDown} />
            </HStack>
          </Button>
        </Popover.Trigger>

        <Popover.Positioner>
          <Popover.Content w={{ base: "xs", sm: "sm", md: "md" }}>
            <Popover.Body>
              <HStack mb={2}>
                <Icon as={FiSearch} />
                <Input
                  size="sm"
                  placeholder={t("planningOrdersNew.searchableSelect.searchPlaceholder")}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </HStack>

              <Box maxH="240px" overflowY="auto" pr={1}>
                {filtered.length === 0 ? (
                  <Text color="gray.500" fontSize="sm">
                    {t("planningOrdersNew.searchableSelect.empty")}
                  </Text>
                ) : (
                  filtered.map((opt) => (
                    <Popover.CloseTrigger key={opt.id} asChild>
                      <Button
                        variant="ghost"
                        size="sm"
                        w="full"
                        justifyContent="flex-start"
                        onClick={() => onChange(opt.id)}
                      >
                        <HStack gap={2}>
                          <Box
                            w="10px"
                            h="10px"
                            borderRadius="full"
                            borderWidth="1px"
                            borderColor="gray.300"
                            bg={String(opt.id) === String(value) ? "gray.700" : "transparent"}
                          />
                          <Text>{opt.descripcion}</Text>
                        </HStack>
                      </Button>
                    </Popover.CloseTrigger>
                  ))
                )}
              </Box>

              <HStack mt={3} justify="space-between">
                <Button
                  size="xs"
                  variant="ghost"
                  onClick={() => {
                    onChange("")
                    setQuery("")
                  }}
                >
                  {t("planningOrdersNew.searchableSelect.clear")}
                </Button>
                <Popover.CloseTrigger asChild>
                  <Button size="xs" variant="subtle">
                    {t("planningOrdersNew.searchableSelect.done")}
                  </Button>
                </Popover.CloseTrigger>
              </HStack>
            </Popover.Body>
          </Popover.Content>
        </Popover.Positioner>
      </Popover.Root>
    </Box>
  )
}

export const DominioPlanningOrdersNewRoute = createRoute({
  path: "/planning/orders/new",
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
    const qc = context.queryClient
    const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
    const role = mapRawRole(currentUser?.role_name)
    if (!isRouteAllowedForRole(role, RouteTemplate.PLANNING_ORDERS_NEW)) {
      const to = getHomeRouteForRole(role)
      throw redirect({
        to,
        params: { dominio: params.dominio },
        replace: true,
      })
    }
  },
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
  const { t } = useTranslation("$dominio")
  const dominio = useDominio()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const preload = DominioPlanningOrdersNewRoute.useSearch() as {
    zonaId?: string; servicioId?: string; opcionId?: string; fecha?: string; hora?: string
  }
  const preloadHora = (preload.hora || "").slice(0, 5)
  const cameFromDisponibilidad = !!preloadHora // para forzar en 409 si procede
  const [userSearch, setUserSearch] = useState<string>("")

  // -------------------
  // PASO 1: USUARIO
  // -------------------
  const {
    data: usersResp,
    isLoading: loadingUsuarios,
    error: errorUsuarios,
  } = useQuery({
    queryKey: ["usuarios", 0, 200, userSearch],
    queryFn: () => UsersService.usersReadUsers(0, 200, userSearch || undefined),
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
  // PASO 2: Cuenta de facturación ligado al usuario
  // -------------------
  const {
    data: cuentasFacturacionDeUsuario = [],
    isFetching: fetchingClientes,
  } = useQuery({
    queryKey: ["cuentasByUser", userId],
    enabled: !!userId,
    queryFn: ({ queryKey }) => {
      const _userId = queryKey[1] as string
      return UsersService.usersGetCuentasPorUsuario(_userId)
    },
  })

  const [cuentaId, setCuentaId] = useState<string>("")
  const [cuentaModalOpen, setCuentaModalOpen] = useState(false)

  // Helper: mismo formato que en la lista/detalle
  const cuentaFacturacionLabel = (c: any) => {
    const tipo = String(c?.tipo_cuenta ?? "").trim()
    const nombre = (String(c?.nombre ?? "").trim() || "-")
    const ap1 = String(c?.apellido_1 ?? "").trim()
    const ap2 = String(c?.apellido_2 ?? "").trim()
    const doc = String(c?.numero_documento ?? "").trim()
    const isPersona = tipo.toLowerCase() === "persona"
    const isEmpresa = tipo.toLowerCase() === "empresa"
    const extra = isPersona ? [ap1, ap2].filter(Boolean).join(" ") : (isEmpresa ? doc : "")
    const text = `${tipo || "-"}\/${nombre}${extra ? ` ${extra}` : ""}`
    const node = (
      <>
        <Text as="span" fontWeight="bold">{tipo || "—"}</Text>
        {` - ${nombre}${extra ? ` ${extra}` : ""}`}
      </>
    )
    return { node, search: text }
  }

  // -------------------
  // PASO 3: DIRECCIÓN (por cuenta)
  // -------------------
  // === helper: dirección en formato bonito (igual que lista/detalle) ===
  const formatDireccion = (d?: any) => {
    if (!d) return "—"
    const parts: string[] = []
    if (d.calle) parts.push(`${d.calle}${d.numero_calle ? ` ${d.numero_calle}` : ""}`)
    if (d.referencia) parts.push(d.referencia)
    if (d.sector) parts.push(d.sector)
    if (d.poblacion) parts.push(d.poblacion)
    if (d.provincia) parts.push(d.provincia)
    if (d.codigo_postal) parts.push(d.codigo_postal)
    const composed = parts.join(", ")
    return composed || d.etiqueta || "—"
  }

  const {
    data: direcciones = [],
    isFetching: fetchingDirs,
    refetch: refetchDirs,
  } = useQuery({
    queryKey: ["direcciones", cuentaId],
    enabled: !!cuentaId,
    queryFn: () => DireccionService.direccionListarDireccionesPorCuenta(cuentaId),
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
        throw new Error(t("planningOrdersNew.stepAddress.errors.numberNaN"))
      }

      return DireccionService.direccionCrearDireccion({
        cuenta_id: cuentaId,
        etiqueta: (nuevaDireccionEtiqueta || "").trim() || null,
        calle: (nuevaCalle || "").trim() || null,
        numero_calle: numero,
        poblacion: (nuevaCiudad || "").trim() || null,
        provincia: (nuevaProvincia || "").trim() || null,
        codigo_postal: (nuevaCP || "").trim() || null,
      })
    },
    onSuccess: () => {
      showSuccessToast(t("planningOrdersNew.stepAddress.successCreated"))
      refetchDirs()
    },
    onError: (e: any) => {
      const msg = e?.body?.detail?.[0]?.msg || t("planningOrdersNew.stepAddress.errors.createFailed")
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
    () => [
      { id: "", descripcion: t("planningOrdersNew.agendaStep.selects.selectZone") },
      ...(zonas ?? []).map((z: any) => ({ id: String(z.id), descripcion: z.nombre })),
    ],
    [zonas, t]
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
    return [
      { id: "", descripcion: t("planningOrdersNew.agendaStep.selects.selectBaseService") },
      ...Array.from(map.values()),
    ]
  }, [lineas, servicios, t])

  const servicioBaseSeleccionado = useMemo(
    () => (servicios as any[]).find(x => String(x.id) === servicioBaseId) ?? null,
    [servicios, servicioBaseId]
  )

  // Horas disponibles (zona + servicio base + fecha)
  const [loadingHoras, setLoadingHoras] = useState(false)
  const [horaOptions, setHoraOptions] = useState<{ id: string; descripcion: string }[]>([
    { id: "", descripcion: t("planningOrdersNew.agendaStep.selects.selectHour") },
  ])

  useEffect(() => {
    if (!zonaId || !servicioBaseId || !fecha) {
      setDiaCerradoMsg(null)
      setHoraOptions([{ id: "", descripcion: t("planningOrdersNew.agendaStep.selects.selectHour") }])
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
          if (dow === 6 && !z.sabado_habil) msg = t("planningOrdersNew.agendaStep.closedDay.saturdayNotEnabled")
          else if (dow === 0 && !z.domingo_habil) msg = t("planningOrdersNew.agendaStep.closedDay.sundayNotEnabled")
          else if (festivoSeleccionado && !z.festivo_habil)
            msg = t("planningOrdersNew.agendaStep.closedDay.holidayNotEnabled")
        }

        if (msg) {
          if (!cancel) {
            setDiaCerradoMsg(msg)
            setHoraOptions([{ id: "", descripcion: t("planningOrdersNew.agendaStep.selects.selectHour") }])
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
        params.set("limit", "10")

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

        const finalOpts = [
          { id: "", descripcion: t("planningOrdersNew.agendaStep.selects.selectHour") },
          ...options,
        ]
        if (!cancel) setHoraOptions(finalOpts)
      } catch (e) {
        console.error("Error consultando disponibilidad", e)
        if (!cancel) {
          setHoraOptions([{ id: "", descripcion: t("planningOrdersNew.agendaStep.selects.selectHour") }])
        }
      } finally {
        if (!cancel) setLoadingHoras(false)
      }
    })()
    return () => { cancel = true }
  }, [zonaId, servicioBaseId, fecha, festivoSeleccionado, preloadHora, lineas, selectedZona, base, hora, t])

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
        cuenta_id: cuentaId as UUID,
        direccion_id: direccionId as UUID,
        observaciones: null,
        metodo_pago: MetodoPago.EFECTIVO,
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
      showSuccessToast(t("planningOrdersNew.toasts.orderCreated"))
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
        t("planningOrdersNew.toasts.orderCreateError")

      if (e?.status === 409) {
        showErrorToast(t("planningOrdersNew.toasts.assignmentConflict"))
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
    !!cuentaId &&
    !!direccionId &&
    lineas.length > 0 &&
    !!zonaId &&
    !!fecha &&
    !!hora

  const hasBaseServiceRecurrence = !!servicioRepText(servicioBaseSeleccionado, t)

  return (
    <Container maxW="full" pb={6}>
      <Heading size="lg" mb={2}>{t("planningOrdersNew.title")}</Heading>
      <Text mb={4}>{t("planningOrdersNew.subtitle")}</Text>

      <Tabs.Root defaultValue="usuario" variant="subtle">
        <Tabs.List>
          <Tabs.Trigger value="usuario">{t("planningOrdersNew.tabs.user")}</Tabs.Trigger>
          <Tabs.Trigger value="cuenta" disabled={!userId}>{t("planningOrdersNew.tabs.billing")}</Tabs.Trigger>
          <Tabs.Trigger value="direccion" disabled={!cuentaId}>{t("planningOrdersNew.tabs.address")}</Tabs.Trigger>
          <Tabs.Trigger value="servicios" disabled={!cuentaId || !direccionId}>{t("planningOrdersNew.tabs.services")}</Tabs.Trigger>
          <Tabs.Trigger
            value="agenda"
            disabled={!userId || !cuentaId || !direccionId || lineas.length === 0}
          >
            {t("planningOrdersNew.tabs.agenda")}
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
                    ? t("planningOrdersNew.stepUser.error403")
                    : t("planningOrdersNew.stepUser.errorGeneric")}
                </Alert.Description>
              </Alert.Root>
            ) : (
              <>
                <Heading size="sm" mb={2}>{t("planningOrdersNew.stepUser.title")}</Heading>
                <HStack gap={2} wrap="wrap">
                  <SearchableSelect
                    placeholder={t("planningOrdersNew.searchableSelect.placeholder")}
                    options={usuarios.map((u: any) => ({
                      id: String(u.id),
                      descripcion: (() => {
                        const base = u.full_name ?? u.name ?? u.username ?? u.email ?? String(u.id)
                        const mail = (u.email || "").trim()
                        const tel = (u.telefono_contacto || "").trim()
                        const extras = [mail, tel].filter(Boolean).join(" / ")
                        return extras ? `${base} (${extras})` : base
                      })(),
                      searchableText: [
                        u.full_name,
                        u.nombre,
                        u.apellido_1,
                        u.apellido_2,
                        u.email,
                        u.telefono_contacto,
                      ].filter(Boolean).join(" "),
                    }))}
                    value={userId}
                    onChange={(id) => {
                      setUserId(id)
                      setCuentaId("")
                      setDireccionId("")
                    }}
                    searchValue={userSearch}
                    onQueryChange={setUserSearch}
                    minW="320px"
                    disabled={!!errorUsuarios}
                    isLoading={loadingUsuarios}
                  />
                  <Button
                    variant="subtle"
                    onClick={() => {
                      setUserId("")
                      setCuentaId("")
                      setDireccionId("")
                    }}
                  >
                    {t("planningOrdersNew.stepUser.clear")}
                  </Button>
                </HStack>
              </>
            )}
          </Box>
        </Tabs.Content>

        {/* Paso 2: Cuenta de Facturación */}
        <Tabs.Content value="cuenta">
          <Box borderWidth="1px" borderRadius="lg" p={4} bg="white">
            {!userId ? (
              <Text>{t("planningOrdersNew.stepBilling.requiresUser")}</Text>
            ) : (
              <>
                <Heading size="sm" mb={2}>{t("planningOrdersNew.stepBilling.title")}</Heading>
                {fetchingClientes ? (
                  <Spinner />
                ) : (cuentasFacturacionDeUsuario as any[]).length > 0 ? (
                  <HStack gap={2} wrap="wrap" mb={3}>
                    <SearchableSelect
                      placeholder={t("planningOrdersNew.stepBilling.placeholder")}
                      options={(cuentasFacturacionDeUsuario as any[]).map((c: any) => {
                        const { node, search } = cuentaFacturacionLabel(c)
                        return {
                          id: String(c.id),
                          descripcion: node,
                          searchableText: search,
                        }
                      })}
                      value={cuentaId}
                      onChange={(id) => {
                        setCuentaId(id)
                        setDireccionId("")
                      }}
                      minW="360px"
                      disabled={fetchingClientes}
                    />
                    <Button
                      variant="subtle"
                      onClick={() => {
                        setCuentaId("")
                        setDireccionId("")
                      }}
                    >
                      {t("planningOrdersNew.stepBilling.clear")}
                    </Button>
                    <Button onClick={() => setCuentaModalOpen(true)}>
                      {t("planningOrdersNew.stepBilling.newBilling")}
                    </Button>
                  </HStack>
                ) : (
                  <HStack gap={3}>
                    <Text color="fg.muted">
                      {t("planningOrdersNew.stepBilling.emptyText")}
                    </Text>
                    <Button onClick={() => setCuentaModalOpen(true)}>
                      {t("planningOrdersNew.stepBilling.newBilling")}
                    </Button>
                  </HStack>
                )}

                <CuentaModal
                  isOpen={cuentaModalOpen}
                  onClose={() => {
                    setCuentaModalOpen(false)
                    if (userId) {
                      qc.invalidateQueries({ queryKey: ["cuentasByUser", userId] })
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
            {!cuentaId ? (
              <Text>{t("planningOrdersNew.stepAddress.requiresClient")}</Text>
            ) : (
              <>
                <Heading size="sm" mb={2}>{t("planningOrdersNew.stepAddress.titleSelect")}</Heading>
                {fetchingDirs ? (
                  <Spinner />
                ) : (
                  <HStack gap={2} wrap="wrap" mb={3}>
                    <SearchableSelect
                      placeholder={t("planningOrdersNew.stepAddress.placeholder")}
                      options={(direcciones as any[]).map((d: any) => ({
                        id: String(d.id),
                        descripcion: formatDireccion(d),
                        searchableText: formatDireccion(d),
                      }))}
                      value={direccionId}
                      onChange={(id) => setDireccionId(id)}
                      minW="360px"
                    />

                    <Button variant="subtle" onClick={() => setDireccionId("")}>
                      {t("planningOrdersNew.stepAddress.clear")}
                    </Button>
                  </HStack>
                )}

                <Heading size="sm" mb={2}>{t("planningOrdersNew.stepAddress.titleCreate")}</Heading>
                <HStack gap={2} wrap="wrap">
                  <Input
                    placeholder={t("planningOrdersNew.stepAddress.inputs.label")}
                    value={nuevaDireccionEtiqueta}
                    onChange={(e) => setNuevaDireccionEtiqueta(e.target.value)}
                    maxW="sm"
                  />
                  <Input
                    placeholder={t("planningOrdersNew.stepAddress.inputs.street")}
                    value={nuevaCalle}
                    onChange={(e) => setNuevaCalle(e.target.value)}
                    maxW="sm"
                  />
                  <Input
                    placeholder={t("planningOrdersNew.stepAddress.inputs.number")}
                    value={nuevoNumero}
                    onChange={(e) => setNuevoNumero(e.target.value)}
                    maxW="100px"
                  />
                  <Input
                    placeholder={t("planningOrdersNew.stepAddress.inputs.postalCode")}
                    value={nuevaCP}
                    onChange={(e) => setNuevaCP(e.target.value)}
                    maxW="100px"
                  />
                  <Input
                    placeholder={t("planningOrdersNew.stepAddress.inputs.city")}
                    value={nuevaCiudad}
                    onChange={(e) => setNuevaCiudad(e.target.value)}
                    maxW="xs"
                  />
                  <Input
                    placeholder={t("planningOrdersNew.stepAddress.inputs.province")}
                    value={nuevaProvincia}
                    onChange={(e) => setNuevaProvincia(e.target.value)}
                    maxW="xs"
                  />
                  <Button onClick={() => crearDireccion.mutate()} disabled={!cuentaId || !nuevoNumero}>
                    {t("planningOrdersNew.stepAddress.createButton")}
                  </Button>
                </HStack>
              </>
            )}
          </Box>
        </Tabs.Content>

        {/* Paso 4: Servicios */}
        <Tabs.Content value="servicios">
          <Box borderWidth="1px" borderRadius="lg" p={4} bg="white">
            <Heading size="sm" mb={2}>{t("planningOrdersNew.servicesStep.title")}</Heading>
            {showPreloadedHint && (
              <Alert.Root status="info" mb={3}>
                <Alert.Indicator />
                <VStack align="start" gap={1}>
                  <Alert.Title>
                    {preloadedOpcionId
                      ? t("planningOrdersNew.servicesStep.preloaded.titleWithOption")
                      : t("planningOrdersNew.servicesStep.preloaded.titleNoOption")}
                  </Alert.Title>
                  <Alert.Description>
                    {preloadedOpcionId
                      ? t("planningOrdersNew.servicesStep.preloaded.descriptionWithOption")
                      : t("planningOrdersNew.servicesStep.preloaded.descriptionNoOption")}
                  </Alert.Description>
                  <Button
                    size="xs"
                    variant="subtle"
                    onClick={() => setShowPreloadedHint(false)}
                  >
                    {t("planningOrdersNew.servicesStep.preloaded.understood")}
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
                  <Table.ColumnHeader>
                    {t("planningOrdersNew.servicesStep.table.headers.service")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader>
                    {t("planningOrdersNew.servicesStep.table.headers.details")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right">
                    {t("planningOrdersNew.servicesStep.table.headers.quantity")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right">
                    {t("planningOrdersNew.servicesStep.table.headers.unitPrice")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right">
                    {t("planningOrdersNew.servicesStep.table.headers.total")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader textAlign="right">
                    {t("planningOrdersNew.servicesStep.table.headers.actions")}
                  </Table.ColumnHeader>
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
                              {t("planningOrdersNew.servicesStep.line.optionPrefix")}{" "}
                              {l.opcion_meta?.descripcion ?? String(l.opcion_servicio_id).slice(0, 6)}
                            </Text>
                          )}
                          {(l.opcion_meta?.repetir_cada ?? 0) > 0 ? (
                            <Text fontSize="xs" color="fg.muted" mt={1}>
                              {t("planningOrdersNew.recurrence.option", {
                                days: l.opcion_meta!.repetir_cada,
                              })}
                            </Text>
                          ) : (
                            servicioRepText(s, t) && (
                              <Text fontSize="xs" color="fg.muted" mt={1}>
                                {servicioRepText(s, t)}
                              </Text>
                            )
                          )}
                        </VStack>
                      </Table.Cell>

                      <Table.Cell>
                        {l.descripcion ?? t("planningOrdersNew.servicesStep.line.noDescription")}
                      </Table.Cell>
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
                            {t("planningOrdersNew.servicesStep.table.edit")}
                          </Button>
                          <Button
                            size="xs"
                            variant="subtle"
                            colorPalette="red"
                            onClick={() => removeLinea(idx)}
                          >
                            {t("planningOrdersNew.servicesStep.table.delete")}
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
            <Heading size="sm" mb={1}>{t("planningOrdersNew.agendaStep.title")}</Heading>
            <Text color="fg.muted" mb={2}>
              {t("planningOrdersNew.agendaStep.description")}
            </Text>

            <VStack align="stretch" gap={4}>
              <Field required label={t("planningOrdersNew.agendaStep.fields.zone")}>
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

              <Field
                required
                label={t("planningOrdersNew.agendaStep.fields.baseService")}
              >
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

                {/* Info servicio base: opción seleccionada, duración, cantidad y recurrencia */}
                {(() => {
                  const lineaBase = lineas.find(l => l.servicio_id === servicioBaseId)
                  return (
                    <>
                      {lineaBase?.opcion_servicio_id && (
                        <Text fontSize="xs" color="fg.muted" mt={1}>
                          {t("planningOrdersNew.agendaStep.baseServiceInfo.selectedOptionPrefix")}{" "}
                          {lineaBase.opcion_meta?.descripcion ??
                            String(lineaBase.opcion_servicio_id).slice(0, 6)}
                          {typeof lineaBase.opcion_meta?.duracion_minutos === "number" &&
                            lineaBase.opcion_meta.duracion_minutos > 0
                            ? ` · ${t("planningOrdersNew.agendaStep.baseServiceInfo.durationPrefix")} ${lineaBase.opcion_meta.duracion_minutos
                            } ${t("planningOrdersNew.agendaStep.baseServiceInfo.durationUnitMinutes")}`
                            : ""}
                          {typeof lineaBase.cantidad === "number" && lineaBase.cantidad > 1
                            ? ` · ${t("planningOrdersNew.agendaStep.baseServiceInfo.quantityPrefixShort")} ${lineaBase.cantidad
                            }`
                            : ""}
                        </Text>
                      )}

                      {(lineaBase?.opcion_meta?.repetir_cada ?? 0) > 0 ? (
                        <Text fontSize="xs" color="fg.muted" mt={1}>
                          {t("planningOrdersNew.agendaStep.baseServiceInfo.optionRepeat", {
                            days: lineaBase!.opcion_meta!.repetir_cada,
                          })}
                        </Text>
                      ) : (servicioBaseSeleccionado && servicioRepText(servicioBaseSeleccionado, t) ? (
                        <Text fontSize="xs" color="fg.muted" mt={1}>
                          {servicioRepText(servicioBaseSeleccionado, t)}
                        </Text>
                      ) : null)}
                    </>
                  )
                })()}
              </Field>

              <HStack gap={3} wrap="wrap">
                <Field required label={t("planningOrdersNew.agendaStep.fields.date")}>
                  <Input type="date" value={fecha} onChange={(e) => setFecha(e.target.value)} />
                </Field>

                <Field required label={t("planningOrdersNew.agendaStep.fields.time")}>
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
                  <Alert.Title>
                    {t("planningOrdersNew.agendaStep.closedDay.title")}
                  </Alert.Title>
                  <Alert.Description>
                    {t("planningOrdersNew.agendaStep.closedDay.description", {
                      reason: diaCerradoMsg,
                    })}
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
          onClick={() =>
            navigate({
              to: "/$dominio/planning/orders",
              params: { dominio: dominio! },
              search: { page: 1 },
            })
          }
          disabled={isCreatingOrder}
        >
          {t("planningOrdersNew.footer.cancel")}
        </Button>

        <Button
          onClick={() => crearOrden.mutate()}
          disabled={!canCreate || isCreatingOrder}
          loading={isCreatingOrder}
        >
          {t("planningOrdersNew.footer.createOrder")}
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
              <Dialog.Title>{t("planningOrdersNew.dialogs.creatingOrder.title")}</Dialog.Title>
            </Dialog.Header>
            <Dialog.Body>
              <VStack align="center" gap={3} py={2}>
                <Spinner />
                <Text fontSize="sm" color="fg.muted" textAlign="center">
                  {hasBaseServiceRecurrence
                    ? t("planningOrdersNew.dialogs.creatingOrder.descriptionWithRecurrence")
                    : t("planningOrdersNew.dialogs.creatingOrder.descriptionSimple")}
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
                <Dialog.Title>{t("planningOrdersNew.dialogs.editLine.title")}</Dialog.Title>
              </Dialog.Header>
              <Dialog.Body>
                <VStack align="stretch" gap={3}>
                  <Input
                    placeholder={t("planningOrdersNew.dialogs.editLine.detailsPlaceholder")}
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
                      aria-label={t("planningOrdersNew.dialogs.editLine.quantityAria")}
                    />
                    <Input
                      type="number"
                      min={0}
                      step="0.01"
                      value={editDraft.precio_unitario}
                      onChange={(e) => setEditDraft(p => p ? { ...p, precio_unitario: parseFloat(e.target.value) } : p)}
                      maxW="180px"
                      aria-label={t("planningOrdersNew.dialogs.editLine.unitPriceAria")}
                      placeholder={t("planningOrdersNew.dialogs.editLine.unitPricePlaceholder")}
                    />
                    <Text ml="auto">
                      <b>{t("planningOrdersNew.dialogs.editLine.totalLabel")}</b>{" "}
                      {money(calcTotal(Number(editDraft.cantidad || 0), Number(editDraft.precio_unitario || 0)))}
                    </Text>
                  </HStack>
                </VStack>
              </Dialog.Body>
              <Dialog.Footer>
                <HStack justify="end" w="full" gap={2}>
                  <Button variant="subtle" onClick={closeEdit}>
                    {t("planningOrdersNew.dialogs.editLine.cancel")}
                  </Button>
                  <Button onClick={saveEdit}>
                    {t("planningOrdersNew.dialogs.editLine.save")}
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
  const { t } = useTranslation("$dominio")
  const [servicioId, setServicioId] = useState<string>("")
  const [opcionId, setOpcionId] = useState<string>("")
  const [opciones, setOpciones] = useState<any[]>([])
  const [loadingOpciones, setLoadingOpciones] = useState<boolean>(false)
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
          setLoadingOpciones(true)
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
        } finally {
          if (!cancel) setLoadingOpciones(false)
        }
      })()
    return () => { cancel = true }
  }, [servicioId, initialOpcionId])

  return (
    <Flex w="full" gap={3} align="end" wrap="nowrap">
      {/* IZQUIERDA: Servicio + Opción + Detalles */}
      <HStack gap={2} flex="1" minW={0}>
        <VStack align="stretch" gap={1} w="260px" flexShrink={0}>
          {/* Servicio (Searchable) */}
          <SearchableSelect
            placeholder={t("planningOrdersNew.lineaPicker.placeholders.selectService")}
            options={(servicios ?? []).map((s: any) => ({
              id: String(s.id),
              descripcion: s.nombre ?? String(s.id),
            }))}
            value={servicioId}
            onChange={(id) => setServicioId(id)}
            minW="260px"
          />

          {/* Texto informativo del servicio (solo si no hay opción elegida) */}
          {servicioSeleccionado && !opcionId && servicioRepText(servicioSeleccionado, t) && (
            <Text fontSize="xs" color="fg.muted">
              {servicioRepText(servicioSeleccionado, t)}
            </Text>
          )}

          {/* Selector de opción/tramo si el servicio tiene opciones */}
          {opciones.length > 0 && (
            <>
              <SearchableSelect
                placeholder={t("planningOrdersNew.lineaPicker.placeholders.selectOption")}
                options={(opciones ?? []).map((o: any) => ({
                  id: String(o.id),
                  descripcion: `${o.descripcion ?? o.nombre ?? o.id}${o?.activo === false ? " · (inactiva)" : ""}`,
                }))}
                value={opcionId}
                onChange={(id) => setOpcionId(id)}
                minW="260px"
                disabled={opciones.length === 0}
                isLoading={loadingOpciones}
              />

              {opciones.length > 0 && !opcionId && (
                <Text fontSize="xs" color="fg.muted">
                  {t("planningOrdersNew.lineaPicker.hints.selectOptionRequired")}
                </Text>
              )}

              {/* Texto informativo de recurrencia por opción */}
              {opcionSeleccionada && opcionRepText(opcionSeleccionada, t) && (
                <Text fontSize="xs" color="fg.muted">
                  {opcionRepText(opcionSeleccionada, t)}
                </Text>
              )}
            </>
          )}
        </VStack>

        <Input
          placeholder={t("planningOrdersNew.lineaPicker.placeholders.details")}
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
          aria-label={t("planningOrdersNew.lineaPicker.inputs.quantityAria")}
        />
        <Input
          type="number"
          min={0}
          step="0.01"
          value={Number.isFinite(precioUnitario) ? precioUnitario : 0}
          onChange={(e) => setPrecioUnitario(parseFloat(e.target.value))}
          w="140px"
          aria-label={t("planningOrdersNew.lineaPicker.inputs.unitPriceAria")}
          placeholder={t("planningOrdersNew.lineaPicker.placeholders.unitPrice")}
        />
      </HStack>

      {/* Total + botón */}
      <Text ml="auto" whiteSpace="nowrap">
        <b>{t("planningOrdersNew.lineaPicker.labels.total")}</b>{" "}
        {money(total)}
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
        {t("planningOrdersNew.lineaPicker.labels.add")}
      </Button>
    </Flex>
  )
}

export default OrderWizardPage
