/* generated using openapi-typescript-codegen -- do not edit */
/* istanbul ignore file */
/* tslint:disable */
/* eslint-disable */
import type { DetalleOrdenServicioCreate } from './DetalleOrdenServicioCreate';
export type OrdenServicioCreate = {
    cliente_id: string;
    direccion_id: string;
    observaciones?: (string | null);
    metodo_pago?: (string | null);
    resumen?: (string | null);
    codigo?: (string | null);
    fecha: string;
    hora_inicio: string;
    zona_id: string;
    detalles: Array<DetalleOrdenServicioCreate>;
};

