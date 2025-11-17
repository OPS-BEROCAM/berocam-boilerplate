/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { CuotaLineaCreate } from './CuotaLineaCreate';
import type { EstadoCuota } from './EstadoCuota';
import type { TipoPagoCuota } from './TipoPagoCuota';
/**
 * Actualización parcial de una cuota:
 * - cambiar estado de pago, tipo de pago, fecha de pago, notas
 * - opcionalmente, reemplazar las líneas
 */
export type CuotaUpdate = {
    direccion_id?: (string | null);
    cliente_id?: (string | null);
    anio?: (number | null);
    mes?: (number | null);
    fecha_vencimiento?: (string | null);
    estado_pago?: (EstadoCuota | null);
    tipo_pago?: (TipoPagoCuota | null);
    fecha_pago?: (string | null);
    notas?: (string | null);
    lineas?: (Array<CuotaLineaCreate> | null);
};

