import { CuotasService, DireccionService, EstadoCuota, TipoPagoCuota } from "@/client" // ajusta ruta si hace falta
import type { DireccionRead } from "@/client"
import { normUnidad } from "./parseCuotasExcel"
import type { CuotaExcelRow } from "./parseCuotasExcel"

export type ImportResult = {
  unidad: string
  anio: number
  mes: number
  cuenta_id?: string | null
  direccion_id?: string | null
  status: "ok_create" | "ok_update" | "skip_no_unidad" | "skip_dominio" | "error"
  error?: string | null
}

function normalizeTipoPago(v: any): TipoPagoCuota | undefined {
  if (v == null) return undefined

  // Si ya viene como enum válido
  const s0 = String(v).trim()
  if (!s0) return undefined

  const s = s0
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "") // quita acentos
    .replace(/\s+/g, "_")
    .replace(/-+/g, "_")

  // alias comunes
  const aliases: Record<string, TipoPagoCuota> = {
    sin_definir: TipoPagoCuota.SIN_DEFINIR,
    indefinido: TipoPagoCuota.SIN_DEFINIR,
    "": TipoPagoCuota.SIN_DEFINIR,

    domiciliacion: TipoPagoCuota.DOMICILIACION,
    "domiciliacion_bancaria": TipoPagoCuota.DOMICILIACION,
    "debito_directo": TipoPagoCuota.DOMICILIACION,

    transferencia: TipoPagoCuota.TRANSFERENCIA,
    "transferencia_bancaria": TipoPagoCuota.TRANSFERENCIA,

    efectivo: TipoPagoCuota.EFECTIVO,

    tarjeta: TipoPagoCuota.TARJETA,
    "tarjeta_credito": TipoPagoCuota.TARJETA,
    "tarjeta_debito": TipoPagoCuota.TARJETA,

    otro: TipoPagoCuota.OTRO,
  }

  // match directo contra enum
  const enumValues = new Set(Object.values(TipoPagoCuota).map((x) => String(x)))
  if (enumValues.has(s)) return s as TipoPagoCuota

  if (aliases[s]) return aliases[s]

  // fallback razonable
  return TipoPagoCuota.SIN_DEFINIR
}

export async function importCuotasFromExcelRows(args: {
  dominioActual: string
  rows: CuotaExcelRow[]
}): Promise<ImportResult[]> {
  const { dominioActual, rows } = args
  const results: ImportResult[] = []

  // 1) Trae direcciones y mapea por unidad
  const direcciones = await DireccionService.direccionListarDirecciones()
  const mapUnidad = new Map<string, DireccionRead>()
  for (const d of direcciones) {
    const key = normUnidad((d as any).unidad)
    if (key) mapUnidad.set(key, d)
  }

  // 2) Procesa secuencialmente (más seguro para no “petar” el backend)
  for (const r of rows) {
    try {
      if (r.dominio && r.dominio.toLowerCase() !== dominioActual.toLowerCase()) {
        results.push({
          unidad: r.unidad,
          anio: r.anio,
          mes: r.mes,
          status: "skip_dominio",
          error: `Dominio '${r.dominio}' no coincide con '${dominioActual}'`,
        })
        continue
      }

      const dir = mapUnidad.get(normUnidad(r.unidad))
      if (!dir) {
        // aquí encaja lo de “DISPONIBLE”: no hay dirección/cuenta -> no se carga
        results.push({
          unidad: r.unidad,
          anio: r.anio,
          mes: r.mes,
          status: "skip_no_unidad",
          error: "Unidad no encontrada en direcciones (posible DISPONIBLE/no cargada).",
        })
        continue
      }

      const tipoPago = normalizeTipoPago((r as any).tipo_pago)

      // Busca cuota existente para esa dirección/cuenta/mes
      const existentes = await CuotasService.cuotasBuscarCuotas(
        (dir as any).id,
        (dir as any).cuenta_id,
        r.anio,
        r.mes,
        undefined,
        undefined,
        1,
        0
      )

      if (existentes.length > 0) {
        const cuota = existentes[0]

        // 1) Si viene tipo_pago, lo actualizamos siempre
        if (tipoPago) {
          await CuotasService.cuotasActualizarCuota(String((cuota as any).id), {
            tipo_pago: tipoPago,
          } as any)
        }

        // 2) Actualiza estado
        if (r.estado === EstadoCuota.PAGADA) {
          // usa endpoint específico para pagada (pone fecha_pago si no se indica)
          await CuotasService.cuotasMarcarCuotaPagada(String((cuota as any).id), { fecha_pago: null } as any)
        } else {
          // si antes estaba pagada y ahora no, limpiamos fecha_pago
          await CuotasService.cuotasActualizarCuota(String((cuota as any).id), {
            estado_pago: r.estado,
            fecha_pago: null,
          } as any)
        }

        results.push({
          unidad: r.unidad,
          anio: r.anio,
          mes: r.mes,
          cuenta_id: (dir as any).cuenta_id,
          direccion_id: (dir as any).id,
          status: "ok_update",
          error: null,
        })
      } else {
        // crear cuota nueva (importe va en una línea)
        const created = await CuotasService.cuotasCrearCuota({
          direccion_id: (dir as any).id,
          cuenta_id: (dir as any).cuenta_id,
          anio: r.anio,
          mes: r.mes,
          estado_pago: r.estado === EstadoCuota.PAGADA ? EstadoCuota.PENDIENTE : r.estado,
          tipo_pago: tipoPago ?? TipoPagoCuota.SIN_DEFINIR,
          lineas: [
            {
              concepto: "Cuota comunidad",
              descripcion: null,
              importe: r.importe,
            },
          ],
          notas: null,
          fecha_vencimiento: null,
        } as any)

        if (r.estado === EstadoCuota.PAGADA) {
          await CuotasService.cuotasMarcarCuotaPagada(String((created as any).id), { fecha_pago: null } as any)
        }

        results.push({
          unidad: r.unidad,
          anio: r.anio,
          mes: r.mes,
          cuenta_id: (dir as any).cuenta_id,
          direccion_id: (dir as any).id,
          status: "ok_create",
          error: null,
        })
      }
    } catch (e: any) {
      results.push({
        unidad: r.unidad,
        anio: r.anio,
        mes: r.mes,
        status: "error",
        error: String(e?.message ?? e),
      })
    }
  }

  return results
}
