// src/hooks/useDisponibilidad.ts
import { useEffect, useMemo, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { OpenAPI } from "@/client"

type DisponibilidadParams = {
  zonaId?: string
  fecha?: string              // "YYYY-MM-DD"
  tipoServicioId?: string
  opcionServicioId?: string
  cantidad?: number           // por defecto 1
  preferHora?: string         // "HH:mm"
  limit?: number              // por defecto 10
  enabled?: boolean           // para desactivar desde fuera (zona cerrada, etc.)
}

type SlotNormalizado = {
  hora_inicio: string   // "HH:mm"
  hora_fin: string      // "HH:mm"
  estado: "valido" | "advertencia"
}

type UseDisponibilidadResult = {
  slots: SlotNormalizado[]
  raw: any | null
  isLoading: boolean
  isFetching: boolean
  error: unknown
}

export function useDisponibilidad(params: DisponibilidadParams): UseDisponibilidadResult {
  const {
    zonaId,
    fecha,
    tipoServicioId,
    opcionServicioId,
    cantidad = 1,
    preferHora,
    limit = 10,
    enabled = true,
  } = params

  // --- 1) Normalizamos y creamos una versión "estable" + debounce 250ms ---
  const [debounced, setDebounced] = useState({
    zonaId,
    fecha,
    tipoServicioId,
    opcionServicioId,
    cantidad,
    preferHora: (preferHora || "").slice(0, 5),
    limit,
  })

  useEffect(() => {
    const id = setTimeout(() => {
      setDebounced({
        zonaId,
        fecha,
        tipoServicioId,
        opcionServicioId,
        cantidad,
        preferHora: (preferHora || "").slice(0, 5),
        limit,
      })
    }, 250)

    return () => clearTimeout(id)
  }, [zonaId, fecha, tipoServicioId, opcionServicioId, cantidad, preferHora, limit])

  const effectiveEnabled =
    enabled &&
    !!debounced.zonaId &&
    !!debounced.fecha &&
    !!(debounced.tipoServicioId)

  // --- 2) queryKey común para TODOS los sitios que usen este hook ---
  const queryKey = useMemo(
    () => [
      "disponibilidad",
      {
        z: debounced.zonaId || "",
        f: debounced.fecha || "",
        ts: debounced.tipoServicioId || "",
        op: debounced.opcionServicioId || "",
        c: debounced.cantidad,
        pref: debounced.preferHora || "",
        l: debounced.limit,
      },
    ],
    [debounced],
  )

  // --- 3) fetcher centralizado a /disponibilidad ---
  const query = useQuery({
    queryKey,
    enabled: effectiveEnabled,
    queryFn: async () => {
      const base: string = (OpenAPI as any)?.BASE || ""
      const endpoint = `${base.replace(/\/$/, "")}/disponibilidad/`

      const search = new URLSearchParams()
      search.set("zona_id", debounced.zonaId!)
      search.set("fecha", debounced.fecha!)
      search.set("limit", String(debounced.limit))

      if (debounced.tipoServicioId) {
        search.set("tipo_servicio_id", debounced.tipoServicioId)
      }
      if (debounced.opcionServicioId) {
        search.set("opcion_servicio_id", debounced.opcionServicioId)
      }
      if (debounced.cantidad != null) {
        search.set("cantidad", String(debounced.cantidad))
      }
      if (debounced.preferHora) {
        search.set("prefer_hora", debounced.preferHora)
      }

      const res = await fetch(`${endpoint}?${search.toString()}`, {
        credentials: (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin",
      })

      const ct = res.headers.get("content-type") || ""
      const bodyText = await res.text().catch(() => "")
      if (!res.ok) throw new Error(bodyText || `Error ${res.status}`)
      if (!ct.includes("application/json")) throw new Error("Respuesta no JSON")

      return JSON.parse(bodyText)
    },
    staleTime: 60_000, // 1 minuto “fresco” (ajusta si quieres)
  })

  // --- 4) Normalizamos slots a algo genérico que vas a usar en los combos ---
  const slots: SlotNormalizado[] = useMemo(() => {
    const data: any = query.data
    if (!data) return []

    const toHHmm = (tVal: any) =>
      typeof tVal === "string" ? tVal.slice(0, 5) : String(tVal).slice(0, 5)

    const rawSlots = Array.isArray(data?.slots)
      ? data.slots
      : Array.isArray(data?.disponibilidad)
      ? data.disponibilidad
      : []

    return (rawSlots as any[])
      .filter((s: any) => s.capacidad_cumplida !== false) // por si falta el campo
      .map((s: any) => ({
        hora_inicio: toHHmm(s.hora_inicio),
        hora_fin: toHHmm(s.hora_fin),
        estado:
          s.motivos && s.motivos.length ? ("advertencia" as const) : ("valido" as const),
      }))
  }, [query.data])

  return {
    slots,
    raw: query.data ?? null,
    isLoading: query.isLoading,
    isFetching: query.isFetching,
    error: query.error,
  }
}
