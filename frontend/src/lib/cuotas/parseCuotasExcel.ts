import * as XLSX from "xlsx";
import { EstadoCuota, TipoPagoCuota } from "@/client" // ajusta si tu import del client es distinto

export type CuotaExcelRow = {
  dominio?: string | null
  unidad: string
  anio: number
  mes: number
  importe: number
  estado: EstadoCuota
  tipo_pago?: TipoPagoCuota | null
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
  if (s.includes("pend")) return EstadoCuota.PENDIENTE
  if (s.includes("pag")) return EstadoCuota.PAGADA
  if (s.includes("imp")) return EstadoCuota.IMPAGADA
  if (s.includes("anu")) return EstadoCuota.ANULADA
  return null
}

const parseTipoPago = (v: unknown): TipoPagoCuota | null => {
  const raw = stripAccents(String(v ?? "")).trim().toLowerCase()
  if (!raw) return null

  // si ya viene exactamente como enum, lo intentamos mapear
  const asEnum = Object.values(TipoPagoCuota).find(
    (tp) => String(tp).toLowerCase() === raw
  )
  if (asEnum) return asEnum as TipoPagoCuota

  // normalizaciones comunes
  const s = raw.replace(/\s+/g, "_")
  if (s.includes("domic")) return TipoPagoCuota.DOMICILIACION
  if (s.includes("transf")) return TipoPagoCuota.TRANSFERENCIA
  if (s.includes("tarj")) return TipoPagoCuota.TARJETA
  if (s.includes("efect")) return TipoPagoCuota.EFECTIVO
  if (s.includes("bizum")) return TipoPagoCuota.BIZUM

  // “sin_definir” / “sin definir”
  if (s.includes("sin") && s.includes("def")) return TipoPagoCuota.SIN_DEFINIR

  return null
}

const parseNumberLoose = (v: unknown): number => {
  if (typeof v === "number") return v
  const s = String(v ?? "").trim()
  if (!s) return 0
  // 1.234,56 -> 1234.56 ; 1234,56 -> 1234.56
  const normalized = s.replace(/\./g, "").replace(",", ".")
  const n = Number(normalized)
  return Number.isFinite(n) ? n : 0
}

export async function parseCuotasExcel(file: File): Promise<CuotaExcelRow[]> {
  const buf = await file.arrayBuffer()
  const wb = XLSX.read(buf, { type: "array" })

  const preferred =
    wb.SheetNames.find((n) => cleanHeader(n).includes("cuotas")) ??
    wb.SheetNames[0]
  const ws = wb.Sheets[preferred]
  if (!ws) return []

  const raw = XLSX.utils.sheet_to_json<Record<string, any>>(ws, { defval: null })
  const rows: CuotaExcelRow[] = []

  for (const r of raw) {
    const rr: Record<string, any> = {}
    for (const [k, v] of Object.entries(r)) rr[cleanHeader(k)] = v

    const unidad = String(rr["unidad"] ?? "").trim()
    if (!unidad) continue

    const anio = Number(rr["anio"] ?? new Date().getFullYear())
    const mes = Number(rr["mes"])
    const importe = parseNumberLoose(rr["importe"])
    const estado = parseEstado(rr["estado"])

    // headers alternativos para tipo de pago
    const tipoPagoRaw =
      rr["tipo_pago"] ??
      rr["tipo"] ??
      rr["tipo_de_pago"] ??
      rr["metodo_pago"] ??
      rr["metodo_de_pago"]

    const tipo_pago = parseTipoPago(tipoPagoRaw)

    if (!anio || !mes || mes < 1 || mes > 12 || !estado) {
      continue
    }

    rows.push({
      dominio: rr["dominio"] ? String(rr["dominio"]).trim() : null,
      unidad,
      anio,
      mes,
      importe,
      estado,
      tipo_pago: tipo_pago ?? null,
    })
  }

  return rows
}
