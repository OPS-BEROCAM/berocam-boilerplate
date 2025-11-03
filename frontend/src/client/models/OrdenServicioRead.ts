/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { ClienteOut } from './ClienteOut';
import type { DetalleOrdenServicioRead } from './DetalleOrdenServicioRead';
import type { DireccionClienteRead } from './DireccionClienteRead';
import type { EstadoOrden } from './EstadoOrden';
export type OrdenServicioRead = {
    cliente_id: string;
    direccion_id: string;
    observaciones?: (string | null);
    metodo_pago?: (string | null);
    resumen?: (string | null);
    codigo?: (string | null);
    id: string;
    estado: EstadoOrden;
    user_id: string;
    empresa_id: string;
    fecha_creacion: string;
    cliente?: (ClienteOut | null);
    direccion?: (DireccionClienteRead | null);
    detalles?: Array<DetalleOrdenServicioRead>;
};

