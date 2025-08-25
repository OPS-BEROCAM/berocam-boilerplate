/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { DetalleOrdenServicioRead } from './DetalleOrdenServicioRead';
import type { EstadoOrden } from './EstadoOrden';
export type OrdenServicioRead = {
    cliente_id: string;
    direccion_id: string;
    observaciones?: (string | null);
    id: string;
    estado: EstadoOrden;
    user_id: string;
    empresa_id: string;
    fecha_creacion: string;
    detalles?: Array<DetalleOrdenServicioRead>;
};

