/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { CuotaLineaCreate } from './CuotaLineaCreate';
import type { EstadoCuota } from './EstadoCuota';
import type { TipoPagoCuota } from './TipoPagoCuota';
/**
 * Crear una cuota de comunidad con sus líneas.
 * El importe_total se calculará en el backend como suma de las líneas.
 */
export type CuotaCreate = {
    direccion_id: string;
    cliente_id: string;
    anio: number;
    mes: number;
    fecha_vencimiento?: (string | null);
    estado_pago?: EstadoCuota;
    tipo_pago?: TipoPagoCuota;
    notas?: (string | null);
    lineas: Array<CuotaLineaCreate>;
};

