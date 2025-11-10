import { useEffect, useMemo, useState } from "react"
import {
  Badge,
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
  chakra,
  VStack,
} from "@chakra-ui/react"
import { createRoute } from "@tanstack/react-router"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { DominioLayoutRoute } from "../_layout"
import {
  EmpresasService,
  RecursosService,
  ZonasGeograficasService,
  type RecursoRead,
  type ZonaGeograficaRead,
  OpenAPI,
} from "@/client"
import { Field } from "@/components/ui/field"
import useCustomToast from "@/hooks/useCustomToast"
import { useDominio } from "@/hooks/useDominio"

import {
  DialogBody,
  DialogCloseTrigger,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogRoot,
  DialogTitle,
} from "@/components/ui/dialog"

import {
  Calendar as RBCalendar,
  momentLocalizer,
} from "react-big-calendar"
import withDragAndDrop from "react-big-calendar/lib/addons/dragAndDrop"
import moment from "moment"
import "moment/locale/es"
import "react-big-calendar/lib/css/react-big-calendar.css"
import "react-big-calendar/lib/addons/dragAndDrop/styles.css"

import {
  FiCalendar,
  FiChevronLeft,
  FiChevronRight,
  FiEdit2,
  FiList,
  FiPlus,
  FiSearch,
  FiTrash2,
} from "react-icons/fi"

import { PhoneInput } from "react-international-phone"
import { parsePhoneNumberFromString } from "libphonenumber-js"
import { PhoneDisplay } from "@/components/ui/PhoneDisplay"

moment.locale("es")
const localizer = momentLocalizer(moment)
const DnDCalendar = withDragAndDrop(RBCalendar as any)
const Select = chakra("select")

export const DominioPlanningResourcesRoute = createRoute({
  path: "/planning/resources",
  getParentRoute: () => DominioLayoutRoute,
  component: PlanningResourcesPage,
})

/* ------------------ Helpers de fecha (solo DATE) ------------------ */
const toDateInput = (iso?: string) => (iso ? String(iso).slice(0, 10) : "")
const fromDateInput = (v: string) => v || ""
const parseDateOnly = (yyyyMmDd: string) => {
  const [y, m, d] = yyyyMmDd.split("-").map(Number)
  return new Date(y, (m ?? 1) - 1, d ?? 1)
}
// --- Helpers horario (HH:mm <-> HH:mm:ss) ---
const apiTimeToHHMM = (t?: string | null) => (t ? String(t).slice(0, 5) : "")
const hhmmToApiTime = (t?: string) => (t && t.length === 5 ? `${t}:00` : t || null)

// --- Credenciales ---
const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin" as RequestCredentials

// end exclusivo para allDay en react-big-calendar (mostramos día final inclusive)
const endExclusive = (yyyyMmDd: string) => {
  const d = parseDateOnly(yyyyMmDd)
  d.setDate(d.getDate() + 1)
  return d
}

/* ------------------ Colores por tipo de recurso ------------------ */
const TIPO_COLORS = [
  "#e0f2fe", // azul claro
  "#fee2e2", // rojo claro
  "#dcfce7", // verde claro
  "#ede9fe", // violeta claro
  "#fef9c3", // amarillo claro
  "#e2e8f0", // gris claro
  "#fde68a", // ámbar claro
]

const getTipoColor = (tipo?: string) => {
  if (!tipo) return "#e5e7eb"
  let h = 0
  for (let i = 0; i < tipo.length; i++) h = (h * 31 + tipo.charCodeAt(i)) >>> 0
  return TIPO_COLORS[h % TIPO_COLORS.length]
}

/* ------------------ Modal de ABM Recurso ------------------ */
type RecursoForm = {
  nombre: string
  tipo_recurso: string
  zona_id: string
  periodo_inicio: string // date (YYYY-MM-DD)
  periodo_fin: string // date (YYYY-MM-DD)
  es_persona: boolean
  telefono: string
}

type DispDiaForm = {
  dia_semana: number   // 0=lun .. 6=dom
  habil: boolean
  hora_inicio: string  // HH:mm ('' si vacío)
  hora_fin: string     // HH:mm ('' si vacío)
}

function RecursoModal({
  isOpen,
  onClose,
  zonas,
  recurso,
  onSaved,
  apiRoot,
}: {
  isOpen: boolean
  onClose: () => void
  zonas: ZonaGeograficaRead[]
  recurso?: RecursoRead | null
  onSaved?: () => void
  apiRoot: string
}) {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const [form, setForm] = useState<RecursoForm>({
    nombre: recurso?.nombre ?? "",
    tipo_recurso: recurso?.tipo_recurso ?? "",
    zona_id: recurso?.zona_id ?? "",
    periodo_inicio: toDateInput(recurso?.periodo_inicio) || "",
    periodo_fin: toDateInput(recurso?.periodo_fin) || "",
    es_persona: (recurso as any)?.es_persona ?? false,
    telefono: (recurso as any)?.telefono ?? "",
  })

  const [telefonoError, setTelefonoError] = useState<string | null>(null)

  useEffect(() => {
    setForm({
      nombre: recurso?.nombre ?? "",
      tipo_recurso: recurso?.tipo_recurso ?? "",
      zona_id: recurso?.zona_id ?? "",
      periodo_inicio: toDateInput(recurso?.periodo_inicio) || "",
      periodo_fin: toDateInput(recurso?.periodo_fin) || "",
      es_persona: (recurso as any)?.es_persona ?? false,
      telefono: (recurso as any)?.telefono ?? "",
    })
    setTelefonoError(null)
  }, [recurso])

  // ---- Disponibilidad semanal ----
  const emptyWeek: DispDiaForm[] = useMemo(
    () =>
      Array.from({ length: 7 }, (_, d) => ({
        dia_semana: d,
        habil: false,
        hora_inicio: "",
        hora_fin: "",
      })),
    []
  )
  const [disp, setDisp] = useState<DispDiaForm[]>(emptyWeek)

  const { data: dispApi } = useQuery({
    queryKey: ["recurso-disponibilidad", recurso?.id],
    enabled: !!recurso?.id && isOpen,
    queryFn: async () => {
      const r = await fetch(`${apiRoot}/recursos/${recurso!.id}/disponibilidad`, {
        credentials: cred,
        headers: { Accept: "application/json" },
      })
      if (!r.ok) throw new Error(await r.text())
      return (await r.json()) as Array<{
        dia_semana: number
        habil: boolean
        hora_inicio: string | null
        hora_fin: string | null
      }>
    },
    staleTime: 60_000,
    retry: 1,
  })

  useEffect(() => {
    if (!isOpen) return
    if (dispApi && Array.isArray(dispApi)) {
      const next = emptyWeek.map((row) => {
        const src = dispApi.find((x) => x.dia_semana === row.dia_semana)
        if (!src) return row
        return {
          dia_semana: src.dia_semana,
          habil: !!src.habil,
          hora_inicio: apiTimeToHHMM(src.hora_inicio),
          hora_fin: apiTimeToHHMM(src.hora_fin),
        }
      })
      setDisp(next)
    } else {
      setDisp(emptyWeek)
    }
  }, [dispApi, isOpen, emptyWeek])

  const dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]

  const validarDisponibilidad = () => {
    for (const it of disp) {
      if (it.habil) {
        if (!it.hora_inicio || !it.hora_fin)
          return showErrorToast(`Completa horas en ${dias[it.dia_semana]}`), false
        if (it.hora_fin <= it.hora_inicio)
          return showErrorToast(`Rango inválido en ${dias[it.dia_semana]}`), false
      }
    }
    return true
  }

  async function guardarDisponibilidad(recursoId: string) {
    const payload = {
      items: disp.map((it) => ({
        dia_semana: it.dia_semana,
        habil: !!it.habil,
        hora_inicio: it.habil ? hhmmToApiTime(it.hora_inicio) : null,
        hora_fin: it.habil ? hhmmToApiTime(it.hora_fin) : null,
      })),
    }
    const r = await fetch(`${apiRoot}/recursos/${recursoId}/disponibilidad`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      credentials: cred,
      body: JSON.stringify(payload),
    })
    if (!r.ok) throw new Error(await r.text())
  }

  // ---- Validación de teléfono (front) ----
  const validateTelefonoFront = (raw: string): string | null => {
    const trimmed = raw.trim()
    if (!trimmed) {
      return "Indica un teléfono para la persona responsable"
    }

    try {
      const phone = parsePhoneNumberFromString(trimmed, "DO")
      if (!phone || !phone.isValid()) {
        return "Número de teléfono no válido"
      }
      return null
    } catch {
      return "Número de teléfono no válido"
    }
  }

  const handleTelefonoBlur = () => {
    if (!form.es_persona) {
      setTelefonoError(null)
      return
    }
    const err = validateTelefonoFront(form.telefono)
    setTelefonoError(err)
  }

  // ---- Mapeo de error del backend (PHONE_INVALID en telefono) ----
  const mapTelefonoApiError = (err: any): boolean => {
    const rawDetail: any =
      err?.body?.detail ??
      err?.response?.data?.detail ??
      err?.detail ??
      err?.message

    if (Array.isArray(rawDetail)) {
      let matchedTelefono = false

      for (const e of rawDetail) {
        const loc = e?.loc ?? e?.location
        const msg = e?.msg ?? e?.message ?? "Valor no válido"

        if (Array.isArray(loc)) {
          const field = loc[loc.length - 1]
          if (field === "telefono") {
            matchedTelefono = true
            let friendly = msg
            if (msg === "PHONE_INVALID") {
              friendly = "Número de teléfono no válido"
            }
            setTelefonoError(friendly)
          }
        }
      }

      return matchedTelefono
    }

    return false
  }

  const createMutation = useMutation({
    mutationFn: (data: RecursoForm) =>
      RecursosService.recursosCrearRecurso({
        nombre: data.nombre,
        tipo_recurso: data.tipo_recurso,
        zona_id: data.zona_id,
        periodo_inicio: fromDateInput(data.periodo_inicio),
        periodo_fin: fromDateInput(data.periodo_fin),
        es_persona: data.es_persona,
        telefono: data.telefono || null,
      } as any),
    onSuccess: async (created: RecursoRead) => {
      try {
        await guardarDisponibilidad(created.id)
        qc.invalidateQueries({ queryKey: ["recurso-disponibilidad", created.id] })
      } catch (e: any) {
        showErrorToast(e?.message || "Recurso creado, pero falló guardar la disponibilidad")
      }
      showSuccessToast("Recurso creado")
      qc.invalidateQueries({ queryKey: ["recursos"] })
      onSaved?.()
      onClose()
    },
    onError: (err: any) => {
      if (mapTelefonoApiError(err)) return
      showErrorToast("No se pudo crear el recurso")
    },
  })

  const updateMutation = useMutation({
    mutationFn: (data: RecursoForm) =>
      RecursosService.recursosActualizarRecurso(recurso!.id, {
        nombre: data.nombre,
        tipo_recurso: data.tipo_recurso,
        zona_id: data.zona_id,
        periodo_inicio: fromDateInput(data.periodo_inicio),
        periodo_fin: fromDateInput(data.periodo_fin),
        es_persona: data.es_persona,
        telefono: data.telefono || null,
      } as any),
    onSuccess: async () => {
      try {
        await guardarDisponibilidad(recurso!.id)
        qc.invalidateQueries({ queryKey: ["recurso-disponibilidad", recurso!.id] })
      } catch (e: any) {
        showErrorToast(e?.message || "Actualizado, pero falló guardar la disponibilidad")
      }
      showSuccessToast("Recurso actualizado")
      qc.invalidateQueries({ queryKey: ["recursos"] })
      onSaved?.()
      onClose()
    },
    onError: (err: any) => {
      if (mapTelefonoApiError(err)) return
      showErrorToast("No se pudo actualizar el recurso")
    },
  })

  const onSubmit = () => {
    const v = form
    if (!v.nombre || !v.tipo_recurso || !v.zona_id)
      return showErrorToast("Completa los campos requeridos")
    if (!v.periodo_inicio || !v.periodo_fin)
      return showErrorToast("Indica el periodo completo")
    if (parseDateOnly(v.periodo_inicio) > parseDateOnly(v.periodo_fin))
      return showErrorToast("El inicio no puede ser mayor que el fin")

    // si es persona, exigir teléfono + validación front
    if (v.es_persona) {
      const err = validateTelefonoFront(v.telefono)
      if (err) {
        setTelefonoError(err)
        return showErrorToast(err)
      }
    } else {
      setTelefonoError(null)
    }

    if (!validarDisponibilidad()) return
    if (recurso?.id) return updateMutation.mutate(v)
    return createMutation.mutate(v)
  }

  return (
    <DialogRoot open={isOpen} onOpenChange={({ open }) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{recurso ? "Editar recurso" : "Nuevo recurso"}</DialogTitle>
        </DialogHeader>
        <DialogBody>
          <HStack gap={4} wrap="wrap">
            <Field label="Nombre" required>
              <Input
                value={form.nombre}
                onChange={(e) => setForm((f) => ({ ...f, nombre: e.target.value }))}
              />
            </Field>
            <Field label="Tipo de recurso" required>
              <Input
                placeholder="técnico / vehículo / equipo..."
                value={form.tipo_recurso}
                onChange={(e) =>
                  setForm((f) => ({ ...f, tipo_recurso: e.target.value }))
                }
              />
            </Field>
            <Field label="Zona" required>
              <Select
                maxW="xs"
                value={form.zona_id}
                onChange={(e) => setForm((f) => ({ ...f, zona_id: e.target.value }))}
              >
                <option value="">— Seleccionar —</option>
                {zonas.map((z) => (
                  <option key={z.id} value={z.id}>
                    {z.nombre}
                  </option>
                ))}
              </Select>
            </Field>
          </HStack>

          {/* Marca si el recurso es una PERSONA */}
          <HStack gap={4} wrap="wrap" mt={3}>
            <Field label="¿Es persona?">
              <HStack>
                <input
                  type="checkbox"
                  checked={form.es_persona}
                  onChange={(e) =>
                    setForm((f) => {
                      const es_persona = e.target.checked
                      if (!es_persona) setTelefonoError(null)
                      return { ...f, es_persona }
                    })
                  }
                />
                <Text fontSize="sm">
                  Marca si este recurso es una persona (técnico / responsable)
                </Text>
              </HStack>
            </Field>

            {form.es_persona && (
              <Field
                label="Teléfono (WhatsApp)"
                invalid={!!telefonoError}
                errorText={telefonoError ?? undefined}
              >
                <PhoneInput
                  defaultCountry="do"
                  value={form.telefono}
                  onChange={(phone) => {
                    setForm((f) => ({ ...f, telefono: phone }))
                    setTelefonoError(null)
                  }}
                  onBlur={handleTelefonoBlur}
                  style={{ maxWidth: "260px" }}
                  inputStyle={{ width: "100%" } as any}
                />
              </Field>
            )}
          </HStack>

          <HStack gap={4} wrap="wrap" mt={4}>
            <Field label="Inicio del periodo" required>
              <Input
                type="date"
                value={form.periodo_inicio}
                onChange={(e) =>
                  setForm((f) => ({ ...f, periodo_inicio: e.target.value }))
                }
              />
            </Field>
            <Field label="Fin del periodo" required>
              <Input
                type="date"
                value={form.periodo_fin}
                onChange={(e) =>
                  setForm((f) => ({ ...f, periodo_fin: e.target.value }))
                }
              />
            </Field>
          </HStack>

          {/* --- DISPONIBILIDAD SEMANAL --- */}
          <Box borderWidth="1px" borderRadius="lg" p={3} mt={2}>
            <Heading size="sm" mb={2}>
              Disponibilidad semanal
            </Heading>
            <VStack align="stretch" gap={3}>
              {disp.map((d, idx) => (
                <HStack key={d.dia_semana} justify="space-between" wrap="wrap" gap={3}>
                  <HStack minW="180px">
                    <input
                      type="checkbox"
                      checked={!!d.habil}
                      onChange={(e) => {
                        const checked = e.target.checked
                        setDisp((rows) =>
                          rows.map((r, i) =>
                            i === idx ? { ...r, habil: checked } : r
                          )
                        )
                      }}
                    />
                    <Text>{dias[d.dia_semana]}</Text>
                  </HStack>
                  <HStack>
                    <Field label="Inicio">
                      <Input
                        type="time"
                        step={60}
                        disabled={!d.habil}
                        value={d.hora_inicio}
                        onChange={(e) => {
                          const v = e.target.value
                          setDisp((rows) =>
                            rows.map((r, i) =>
                              i === idx ? { ...r, hora_inicio: v } : r
                            )
                          )
                        }}
                      />
                    </Field>
                    <Field label="Fin">
                      <Input
                        type="time"
                        step={60}
                        disabled={!d.habil}
                        value={d.hora_fin}
                        onChange={(e) => {
                          const v = e.target.value
                          setDisp((rows) =>
                            rows.map((r, i) =>
                              i === idx ? { ...r, hora_fin: v } : r
                            )
                          )
                        }}
                      />
                    </Field>
                  </HStack>
                </HStack>
              ))}
            </VStack>
          </Box>
        </DialogBody>
        <DialogFooter gap={2}>
          <Button variant="ghost" onClick={onClose} type="button">
            Cancelar
          </Button>
          <Button onClick={onSubmit}>{recurso ? "Guardar" : "Crear"}</Button>
        </DialogFooter>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

/* ---- Subcomponente: resumen de disponibilidad para la tabla ---- */
function RecursoDispCell({ recursoId, apiRoot }: { recursoId: string; apiRoot: string }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["recurso-disponibilidad", recursoId],
    queryFn: async () => {
      const r = await fetch(`${apiRoot}/recursos/${recursoId}/disponibilidad`, {
        credentials: cred,
        headers: { Accept: "application/json" },
      })
      if (!r.ok) throw new Error(await r.text())
      return (await r.json()) as Array<{
        dia_semana: number
        habil: boolean
        hora_inicio: string | null
        hora_fin: string | null
      }>
    },
    staleTime: 60_000,
    retry: 1,
  })

  const summary = useMemo(() => {
    if (!data || data.length === 0) return ""
    const dias = ["L", "M", "X", "J", "V", "S", "D"]
    const by = (d: number) =>
      data.find((x) => x.dia_semana === d) || {
        habil: false,
        hora_inicio: null,
        hora_fin: null,
      }

    const daySig = (d: number) => {
      const it = by(d)
      if (!it.habil) return "—"
      return `${apiTimeToHHMM(it.hora_inicio)}–${apiTimeToHHMM(it.hora_fin)}`
    }

    const sig0 = daySig(0)
    const allEqual = [1, 2, 3, 4, 5, 6].every((i) => daySig(i) === sig0)
    if (allEqual) return `L–D ${sig0}`

    type Run = { start: number; end: number; sig: string }
    const runs: Run[] = []
    let cur: Run = { start: 0, end: 0, sig: sig0 }
    for (let d = 1; d < 7; d++) {
      const s = daySig(d)
      if (s === cur.sig) cur.end = d
      else {
        runs.push(cur)
        cur = { start: d, end: d, sig: s }
      }
    }
    runs.push(cur)

    const fmtRun = (r: Run) => {
      const label = r.start === r.end ? dias[r.start] : `${dias[r.start]}–${dias[r.end]}`
      return `${label} ${r.sig}`
    }

    return runs.map(fmtRun).join(" · ")
  }, [data])

  if (isLoading)
    return (
      <Text fontSize="xs" color="fg.muted">
        Cargando disponibilidad…
      </Text>
    )
  if (isError)
    return (
      <Text fontSize="xs" color="fg.muted">
        —
      </Text>
    )

  return (
    <Text
      fontSize="xs"
      color="fg.muted"
      title={summary || "Sin disponibilidad configurada"}
    >
      {summary || "—"}
    </Text>
  )
}

/* ------------------ Página ------------------ */
function PlanningResourcesPage() {
  const dominio = useDominio()
  const apiRoot = useMemo(() => {
    const base = (OpenAPI as any)?.BASE || ""
    return String(base).replace(/\/$/, "")
  }, [])
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  // catálogos
  const { data: zonas } = useQuery({
    queryKey: ["zonas"],
    queryFn: () => ZonasGeograficasService.zonasGeograficasListarZonas(),
    staleTime: 5 * 60_000,
  })

  // empresa del dominio actual
  const { data: empresaActual } = useQuery({
    queryKey: ["empresa-por-dominio", dominio],
    enabled: Boolean(dominio),
    queryFn: () => EmpresasService.empresasObtenerEmpresaPorDominio(dominio!),
    staleTime: 10 * 60_000,
  })

  // recursos
  const {
    data: recursos,
    isLoading: loadingRecursos,
  } = useQuery({
    queryKey: ["recursos"],
    queryFn: () => RecursosService.recursosListarRecursos(),
    staleTime: 60_000,
  })

  // label zona/empresa
  const zoneLabel = useMemo(() => {
    const map = new Map<string, string>()
    ;(zonas ?? []).forEach((z: any) => map.set(String(z.id), z.nombre))
    return (id?: string) => (id ? map.get(String(id)) ?? String(id) : "")
  }, [zonas])

  const empresaLabel = useMemo(() => {
    const idEmpresaActual = empresaActual?.id ? String(empresaActual.id) : null
    const nombreEmpresaActual =
      (empresaActual as any)?.nombre ??
      (empresaActual as any)?.razon_social ??
      (empresaActual as any)?.display_name ??
      ""

    return (id?: string) => {
      if (!id) return ""
      if (idEmpresaActual && String(id) === idEmpresaActual) {
        return nombreEmpresaActual || "—"
      }
      return String(id).slice(0, 8)
    }
  }, [empresaActual])

  // filtros y vista
  const [view, setView] = useState<"table" | "calendar">("table")
  const [q, setQ] = useState("")
  const [zonaFilter, setZonaFilter] = useState<string>("__all__")
  const [tipoFilter, setTipoFilter] = useState<string>("__all__")

  const tiposDisponibles = useMemo(() => {
    const set = new Set<string>()
    ;(recursos ?? []).forEach((r) => r?.tipo_recurso && set.add(r.tipo_recurso))
    const arr = Array.from(set)
    arr.sort()
    return ["__all__", ...arr]
  }, [recursos])

  const recursosFiltrados = useMemo(() => {
    let list = (recursos ?? []) as RecursoRead[]
    if (q.trim()) {
      const s = q.trim().toLowerCase()
      list = list.filter(
        (r) =>
          (r.nombre ?? "").toLowerCase().includes(s) ||
          (r.tipo_recurso ?? "").toLowerCase().includes(s),
      )
    }
    if (zonaFilter !== "__all__")
      list = list.filter((r) => String(r.zona_id) === zonaFilter)
    if (tipoFilter !== "__all__")
      list = list.filter((r) => String(r.tipo_recurso) === tipoFilter)
    return list
  }, [recursos, q, zonaFilter, tipoFilter])

  // ABM
  const [isOpen, setIsOpen] = useState(false)
  const [selected, setSelected] = useState<RecursoRead | null>(null)

  const deleteRecurso = useMutation({
    mutationFn: (id: string) => RecursosService.recursosEliminarRecurso(id),
    onSuccess: () => {
      showSuccessToast("Recurso eliminado")
      qc.invalidateQueries({ queryKey: ["recursos"] })
    },
    onError: () => showErrorToast("No se pudo eliminar el recurso"),
  })

  // navegación mes calendario
  const [currentDate, setCurrentDate] = useState<Date>(new Date())
  const onPrev = () =>
    setCurrentDate((d) => moment(d).subtract(1, "month").toDate())
  const onNext = () => setCurrentDate((d) => moment(d).add(1, "month").toDate())

  return (
    <Container maxW="full" pb={6}>
      <Heading size="lg" mb={2}>
        Recursos
      </Heading>

      {/* Filtros */}
      <Box mb={3} overflowX="auto">
        <Flex gap={3} wrap="wrap" align="center">
          <Box
            position="relative"
            maxW={{ base: "100%", md: "360px" }}
            w={{ base: "100%", md: "360px" }}
          >
            <Box
              position="absolute"
              left="10px"
              top="50%"
              transform="translateY(-50%)"
              pointerEvents="none"
            >
              <FiSearch />
            </Box>
            <Input
              pl="32px"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Nombre o tipo…"
            />
          </Box>

          <Select
            maxW="xs"
            value={zonaFilter}
            onChange={(e) => setZonaFilter(e.target.value)}
          >
            <option value="__all__">Todas las zonas</option>
            {(zonas ?? []).map((z: any) => (
              <option key={z.id} value={z.id}>
                {z.nombre}
              </option>
            ))}
          </Select>

          <Select
            maxW="xs"
            value={tipoFilter}
            onChange={(e) => setTipoFilter(e.target.value)}
          >
            {tiposDisponibles.map((t) => (
              <option key={t} value={t}>
                {t === "__all__" ? "Todos los tipos" : t}
              </option>
            ))}
          </Select>

          <Button
            variant="subtle"
            onClick={() => {
              setZonaFilter("__all__")
              setTipoFilter("__all__")
              setQ("")
            }}
          >
            Limpiar filtros
          </Button>
        </Flex>
      </Box>

      {/* Fila 2: CTA izquierda / selector de vista derecha */}
      <Flex mb={4} align="center" justify="space-between" wrap="wrap" gap={3}>
        <Button
          onClick={() => {
            setSelected(null)
            setIsOpen(true)
          }}
        >
          <HStack gap={2}>
            <FiPlus />
            <span>Nuevo recurso</span>
          </HStack>
        </Button>

        <HStack>
          <Button
            variant={view === "table" ? "solid" : "subtle"}
            onClick={() => setView("table")}
          >
            <HStack gap={2}>
              <FiList />
              <span>Tabla</span>
            </HStack>
          </Button>
          <Button
            variant={view === "calendar" ? "solid" : "subtle"}
            onClick={() => setView("calendar")}
          >
            <HStack gap={2}>
              <FiCalendar />
              <span>Calendario</span>
            </HStack>
          </Button>
        </HStack>
      </Flex>

      {/* Tabla o Calendario */}
      {view === "table" ? (
        loadingRecursos ? (
          <Flex justify="center" py={10}>
            <Spinner size="lg" />
          </Flex>
        ) : (
          <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden">
            <Table.Root>
              <Table.Header>
                <Table.Row>
                  <Table.ColumnHeader>Nombre</Table.ColumnHeader>
                  <Table.ColumnHeader>Tipo</Table.ColumnHeader>
                  <Table.ColumnHeader>Persona / Teléfono</Table.ColumnHeader>
                  <Table.ColumnHeader>Zona</Table.ColumnHeader>
                  <Table.ColumnHeader>Periodo/Disponibilidad</Table.ColumnHeader>
                  <Table.ColumnHeader>Empresa</Table.ColumnHeader>
                  <Table.ColumnHeader />
                </Table.Row>
              </Table.Header>
              <Table.Body>
                {(recursosFiltrados ?? []).map((r) => {
                  const esPersona = (r as any).es_persona as boolean | undefined
                  const telefono = (r as any).telefono as string | undefined
                  return (
                    <Table.Row key={r.id}>
                      <Table.Cell>
                        <Text fontWeight="semibold">
                          {r.nombre}
                          {esPersona && (
                            <Badge ml={2} colorPalette="green">
                              Persona
                            </Badge>
                          )}
                        </Text>
                      </Table.Cell>
                      <Table.Cell>{r.tipo_recurso}</Table.Cell>
                      <Table.Cell>
                        <HStack gap={2}>
                          <input
                            type="checkbox"
                            disabled
                            checked={!!esPersona}
                          />
                        {esPersona ? (
                            telefono ? (
                              <PhoneDisplay value={telefono} />
                            ) : (
                              <Text fontSize="xs" color="fg.muted">Sin teléfono</Text>
                            )
                          ) : (
                            <Text fontSize="xs" color="fg.muted">—</Text>
                          )}
                        </HStack>
                      </Table.Cell>
                      <Table.Cell>{zoneLabel(r.zona_id)}</Table.Cell>
                      <Table.Cell>
                        <VStack align="start" gap={1}>
                          <Text fontSize="sm" color="fg.muted">
                            {parseDateOnly(r.periodo_inicio).toLocaleDateString()} —{" "}
                            {parseDateOnly(r.periodo_fin).toLocaleDateString()}
                          </Text>
                          <RecursoDispCell recursoId={r.id} apiRoot={apiRoot} />
                        </VStack>
                      </Table.Cell>
                      <Table.Cell>
                        <Badge>{empresaLabel(r.empresa_id)}</Badge>
                      </Table.Cell>
                      <Table.Cell>
                        <HStack justify="end" gap={2}>
                          <IconButton
                            aria-label="Editar"
                            size="xs"
                            variant="ghost"
                            onClick={() => {
                              setSelected(r)
                              setIsOpen(true)
                            }}
                          >
                            <FiEdit2 />
                          </IconButton>
                          <IconButton
                            aria-label="Eliminar"
                            size="xs"
                            variant="ghost"
                            onClick={() => deleteRecurso.mutate(r.id)}
                          >
                            <FiTrash2 />
                          </IconButton>
                        </HStack>
                      </Table.Cell>
                    </Table.Row>
                  )
                })}
              </Table.Body>
            </Table.Root>

            {(recursosFiltrados ?? []).length === 0 && (
              <Box p={6}>
                <Text color="gray.600">
                  No hay recursos con los filtros aplicados.
                </Text>
              </Box>
            )}
          </Box>
        )
      ) : (
        <Box borderWidth="1px" borderRadius="lg" bg="white" overflow="hidden" p={3}>
          <HStack justify="space-between" mb={3} wrap="wrap" gap={3}>
            <HStack>
              <IconButton aria-label="Mes anterior" variant="ghost" onClick={onPrev}>
                <FiChevronLeft />
              </IconButton>
              <Text fontWeight="bold">
                {moment(currentDate).format("MMMM YYYY")}
              </Text>
              <IconButton aria-label="Mes siguiente" variant="ghost" onClick={onNext}>
                <FiChevronRight />
              </IconButton>
            </HStack>

            <HStack gap={3} wrap="wrap">
              {Array.from(
                new Set((recursosFiltrados ?? []).map((r) => r.tipo_recurso)),
              ).map((t) => (
                <HStack key={t} gap={2}>
                  <Box
                    w="12px"
                    h="12px"
                    borderRadius="2px"
                    bg={getTipoColor(t)}
                    border="1px solid rgba(0,0,0,0.15)"
                  />
                  <Text fontSize="sm">{t}</Text>
                </HStack>
              ))}
            </HStack>
          </HStack>

          <DnDCalendar
            culture="es"
            localizer={localizer}
            toolbar={false}
            views={["month"]}
            popup
            events={(recursosFiltrados ?? []).map((r) => ({
              id: r.id,
              title: r.nombre,
              start: parseDateOnly(r.periodo_inicio),
              end: endExclusive(r.periodo_fin),
              resource: r,
              allDay: true,
            }))}
            startAccessor="start"
            endAccessor="end"
            date={currentDate}
            onNavigate={(d) => setCurrentDate(d)}
            style={{ height: "86vh" }}
            messages={{
              date: "Fecha",
              time: "Hora",
              event: "Evento",
              allDay: "Todo el día",
              week: "Semana",
              work_week: "Semana laboral",
              day: "Día",
              month: "Mes",
              previous: "Anterior",
              next: "Siguiente",
              yesterday: "Ayer",
              tomorrow: "Mañana",
              today: "Hoy",
              agenda: "Agenda",
              noEventsInRange: "No hay eventos en este rango",
              showMore: (total: number) => `+ Ver más (${total})`,
            } as any}
            eventPropGetter={(event) => {
              const c = getTipoColor(event?.resource?.tipo_recurso)
              return {
                style: {
                  backgroundColor: c,
                  border: "1px solid rgba(0,0,0,0.2)",
                  borderRadius: "6px",
                  color: "#111827",
                  fontWeight: 600,
                  padding: "2px 4px",
                },
                title: `${event.title}\nTipo: ${
                  event?.resource?.tipo_recurso
                }\nZona: ${zoneLabel(event?.resource?.zona_id)}`,
              }
            }}
          />
        </Box>
      )}

      <RecursoModal
        isOpen={isOpen}
        onClose={() => setIsOpen(false)}
        zonas={(zonas ?? []) as ZonaGeograficaRead[]}
        recurso={selected}
        onSaved={() => {}}
        apiRoot={apiRoot}
      />
    </Container>
  )
}

export default PlanningResourcesPage
 