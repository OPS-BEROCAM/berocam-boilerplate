import * as XLSX from "xlsx"
import { EstadoCuota } from "@/client" // ajusta si tu import del client es distinto

export type CuotaExcelRow = {
  dominio?: string | null
  unidad: string
  anio: number
  mes: number
  importe: number
  estado: EstadoCuota
}

const stripAccents = (s: string) =>
  s.normalize("NFD").replace(/[\u0300-\u036f]/g, "")

const cleanHeader = (h: unknown) => {
  const s = stripAccents(String(h ?? ""))
    .trim()
    .toLowerCase()
    .replace(/\s+/g, "_")
  return s
}

export const normUnidad = (u: unknown) =>
  String(u ?? "")
    .trim()
    .replace(/\s+/g, " ")
    .toLowerCase()

const parseEstado = (v: unknown): EstadoCuota | null => {
  const s = stripAccents(String(v ?? "")).trim().toLowerCase()
  if (!s) return null
  if (s === "pendiente") return EstadoCuota.PENDIENTE
  if (s === "pagada" || s === "pagado") return EstadoCuota.PAGADA
  if (s === "impagada" || s === "impagado") return EstadoCuota.IMPAGADA
  if (s === "anulada" || s === "anulado") return EstadoCuota.ANULADA
  // también acepta cosas tipo "PAGADA "
  if (s.includes("pend")) return EstadoCuota.PENDIENTE
  if (s.includes("pag")) return EstadoCuota.PAGADA
  if (s.includes("imp")) return EstadoCuota.IMPAGADA
  if (s.includes("anu")) return EstadoCuota.ANULADA
  return null
}

export async function parseCuotasExcel(file: File): Promise<CuotaExcelRow[]> {
  const buf = await file.arrayBuffer()
  const wb = XLSX.read(buf, { type: "array" })

  // prioriza una hoja con nombre típico
  const preferred =
    wb.SheetNames.find((n) => cleanHeader(n).includes("cuotas")) ?? wb.SheetNames[0]
  const ws = wb.Sheets[preferred]
  if (!ws) return []

  const raw = XLSX.utils.sheet_to_json<Record<string, any>>(ws, { defval: null })
  const rows: CuotaExcelRow[] = []

  for (const r of raw) {
    // normaliza headers
    const rr: Record<string, any> = {}
    for (const [k, v] of Object.entries(r)) rr[cleanHeader(k)] = v

    const unidad = String(rr["unidad"] ?? "").trim()
    if (!unidad) continue

    const anio = Number(rr["anio"] ?? new Date().getFullYear())
    const mes = Number(rr["mes"])
    const importe = Number(rr["importe"] ?? 0)
    const estado = parseEstado(rr["estado"])

    if (!anio || !mes || mes < 1 || mes > 12 || !estado) {
      // si quieres, puedes lanzar error; aquí lo saltamos
      continue
    }

    rows.push({
      dominio: rr["dominio"] ? String(rr["dominio"]).trim() : null,
      unidad,
      anio,
      mes,
      importe: Number.isFinite(importe) ? importe : 0,
      estado,
    })
  }

  return rows
}
