/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { DetalleOrdenServicioCreate } from './DetalleOrdenServicioCreate';
import type { EstadoOrden } from './EstadoOrden';
export type OrdenServicioUpdate = {
    cliente_id?: (string | null);
    direccion_id?: (string | null);
    observaciones?: (string | null);
    metodo_pago?: (string | null);
    resumen?: (string | null);
    cotizacion?: (string | null);
    codigo?: (string | null);
    estado?: (EstadoOrden | null);
    detalles?: (Array<DetalleOrdenServicioCreate> | null);
};

