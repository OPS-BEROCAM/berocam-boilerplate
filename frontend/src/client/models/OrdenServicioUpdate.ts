/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { DetalleOrdenServicioCreate } from './DetalleOrdenServicioCreate';
import type { EstadoOrden } from './EstadoOrden';
import type { MetodoPago } from './MetodoPago';
export type OrdenServicioUpdate = {
    cuenta_id?: (string | null);
    direccion_id?: (string | null);
    observaciones?: (string | null);
    metodo_pago?: (MetodoPago | null);
    resumen?: (string | null);
    cotizacion?: (string | null);
    codigo?: (string | null);
    estado?: (EstadoOrden | null);
    detalles?: (Array<DetalleOrdenServicioCreate> | null);
};

