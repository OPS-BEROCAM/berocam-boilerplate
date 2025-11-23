/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { CuotaLineaRead } from './CuotaLineaRead';
import type { EstadoCuota } from './EstadoCuota';
import type { TipoPagoCuota } from './TipoPagoCuota';
/**
 * Representación completa de la cuota que se devuelve al front.
 * Incluye campos derivados (labels de dirección y propietario).
 */
export type CuotaRead = {
    direccion_id: string;
    cliente_id: string;
    anio: number;
    mes: number;
    fecha_vencimiento?: (string | null);
    estado_pago?: EstadoCuota;
    tipo_pago?: TipoPagoCuota;
    notas?: (string | null);
    id: string;
    empresa_id: string;
    importe_total: number;
    fecha_pago?: (string | null);
    created_at: string;
    updated_at: string;
    direccion_label?: (string | null);
    propietario_nombre?: (string | null);
    propietario_email?: (string | null);
    propietario_telefono?: (string | null);
    lineas?: Array<CuotaLineaRead>;
};

