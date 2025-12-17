import { CuotasService, DireccionService, EstadoCuota } from "@/client" // ajusta ruta si hace falta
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
    const key = normUnidad(d.unidad)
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

      // Busca cuota existente para esa dirección/cuenta/mes
      const existentes = await CuotasService.cuotasBuscarCuotas(
        dir.id,
        dir.cuenta_id,
        r.anio,
        r.mes,
        undefined,
        undefined,
        1,
        0
      )

      if (existentes.length > 0) {
        const cuota = existentes[0]

        if (r.estado === EstadoCuota.PAGADA) {
          // usa endpoint específico para pagada (pone fecha_pago si no se indica)
          await CuotasService.cuotasMarcarCuotaPagada(cuota.id, { fecha_pago: null })
        } else {
          // si antes estaba pagada y ahora no, limpiamos fecha_pago
          await CuotasService.cuotasActualizarCuota(cuota.id, {
            estado_pago: r.estado,
            fecha_pago: null,
          })
        }

        results.push({
          unidad: r.unidad,
          anio: r.anio,
          mes: r.mes,
          cuenta_id: dir.cuenta_id,
          direccion_id: dir.id,
          status: "ok_update",
          error: null,
        })
      } else {
        // crear cuota nueva (importe va en una línea)
        const created = await CuotasService.cuotasCrearCuota({
          direccion_id: dir.id,
          cuenta_id: dir.cuenta_id,
          anio: r.anio,
          mes: r.mes,
          estado_pago: r.estado === EstadoCuota.PAGADA ? EstadoCuota.PENDIENTE : r.estado,
          lineas: [
            {
              concepto: "Cuota comunidad",
              descripcion: null,
              importe: r.importe,
            },
          ],
          notas: null,
          fecha_vencimiento: null,
        })

        if (r.estado === EstadoCuota.PAGADA) {
          await CuotasService.cuotasMarcarCuotaPagada(created.id, { fecha_pago: null })
        }

        results.push({
          unidad: r.unidad,
          anio: r.anio,
          mes: r.mes,
          cuenta_id: dir.cuenta_id,
          direccion_id: dir.id,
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
